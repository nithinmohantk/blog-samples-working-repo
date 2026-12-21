// moe-trace: records which experts the router selects for every token, in every MoE layer.
//
// It uses the scheduler's eval callback, the same hook as examples/eval-callback, so the model
// and the router are not modified. For each MoE layer it reads two graph nodes:
//   ffn_moe_probs-<layer>    router probabilities, [n_expert, n_tokens], F32
//   ffn_moe_argsort-<layer>  expert ids sorted by probability, [n_expert, n_tokens], I32
// and, when the model has one, shared_expert_gate_sigmoid-<layer>.
//
// Output: one CSV row per (token, layer):
//   doc,phase,pos,layer,token_id,shared_gate,mass,id_0..id_{k-1},w_0..w_{k-1}
// "mass" is the share of router probability held by the k selected experts before renormalisation.
//
// Built against llama.cpp b13435. The callback runs the graph node by node, so this is slow; it is a
// measurement tool, not a benchmark.

#include "arg.h"
#include "common.h"
#include "log.h"
#include "llama.h"
#include "ggml.h"
#include "ggml-backend.h"

#include <clocale>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

struct pending_row {
    int64_t pos;
    llama_token tok;
    std::vector<int32_t> ids;
};

struct layer_rows {
    std::vector<float>   probs;   // last router probabilities of this layer, [n_expert, n_tokens]
    int64_t              n_expert = 0;
    int64_t              n_tokens = 0;
    std::vector<float>   w_raw;   // probabilities of the selected experts, [k, n_tokens], if the graph has that node
    std::vector<pending_row> pending; // rows of the current ubatch, written when the layer is complete
    int64_t              seen = 0;    // tokens already traced for this layer in this document
};

struct trace_state {
    FILE *      out      = nullptr;
    std::string doc;
    int         k        = 0;
    int64_t     n_prompt = 0;
    std::vector<llama_token> tokens; // every token fed so far, by position
    std::map<int, layer_rows> layers;
    std::map<std::string, bool> reported; // node kinds already described on stderr
    int64_t     rows     = 0;
};

static bool starts_with(const char * s, const char * p) { return strncmp(s, p, strlen(p)) == 0; }

static int layer_of(const char * name) {
    const char * dash = strrchr(name, '-');
    return dash ? atoi(dash + 1) : -1;
}

// writes the rows of one ubatch of one layer
static void flush_layer(trace_state & st, int il, layer_rows & lr, const float * gate, int64_t n_gate) {
    const int64_t n = (int64_t) lr.pending.size();
    const bool have_w     = (int64_t) lr.w_raw.size() == n * st.k;
    const bool have_probs = !have_w && lr.n_tokens == n && (int64_t) lr.probs.size() == lr.n_expert * n;
    std::vector<float> w(st.k);
    for (int64_t j = 0; j < n; j++) {
        const pending_row & r = lr.pending[j];
        float mass = 0.0f;
        for (int e = 0; e < st.k; e++) {
            w[e] = have_w ? lr.w_raw[j * st.k + e] : have_probs ? lr.probs[j * lr.n_expert + r.ids[e]] : 0.0f;
            mass += w[e];
        }
        fprintf(st.out, "%s,%s,%lld,%d,%d,%.4f,%.5f", st.doc.c_str(), r.pos < st.n_prompt ? "prompt" : "gen",
                (long long) r.pos, il, r.tok, (gate && j < n_gate) ? gate[j] : -1.0f, mass);
        for (int e = 0; e < st.k; e++) { fprintf(st.out, ",%d", r.ids[e]); }
        for (int e = 0; e < st.k; e++) { fprintf(st.out, ",%.5f", mass > 0 ? w[e] / mass : 0.0f); }
        fputc('\n', st.out);
        st.rows++;
    }
    lr.pending.clear();
    lr.w_raw.clear();
}

static bool cb_trace(struct ggml_tensor * t, bool ask, void * user_data) {
    auto & st = *(trace_state *) user_data;
    const char * name = t->name;

    const bool is_probs   = starts_with(name, "ffn_moe_probs-");
    const bool is_sort    = starts_with(name, "ffn_moe_argsort-");
    const bool is_weights = starts_with(name, "ffn_moe_weights-");
    const bool is_shared  = starts_with(name, "shared_expert_gate_sigmoid-");

    if (ask) {
        // describe each MoE node of the first layer once, to make a missing node visible in the log
        if (starts_with(name, "ffn_moe_") && layer_of(name) == 0 && !st.reported[name]) {
            st.reported[name] = true;
            fprintf(stderr, "moe-trace: node %s type=%s shape=[%lld,%lld,%lld] op=%s\n", name, ggml_type_name(t->type),
                    (long long) t->ne[0], (long long) t->ne[1], (long long) t->ne[2], ggml_op_name(t->op));
        }
        return is_probs || is_sort || is_weights || is_shared;
    }

    const int il = layer_of(name);
    layer_rows & lr = st.layers[il];

    if (is_probs) {
        if (t->type != GGML_TYPE_F32 || t->ne[1] == 0) { return true; }
        lr.n_expert = t->ne[0];
        lr.n_tokens = t->ne[1];
        lr.probs.resize(lr.n_expert * lr.n_tokens);
        ggml_backend_tensor_get(t, lr.probs.data(), 0, lr.probs.size() * sizeof(float));
        return true;
    }

    if (is_sort) {
        const int64_t n_expert = t->ne[0];
        const int64_t n_tokens = t->ne[1];
        if (t->type != GGML_TYPE_I32 || n_tokens == 0 || n_expert < st.k) { return true; }
        // rows left over from a ubatch with no shared gate
        flush_layer(st, il, lr, nullptr, 0);

        std::vector<int32_t> ids(n_expert * n_tokens);
        ggml_backend_tensor_get(t, ids.data(), 0, ids.size() * sizeof(int32_t));
        for (int64_t j = 0; j < n_tokens; j++) {
            pending_row r;
            r.pos = lr.seen + j;
            r.tok = r.pos < (int64_t) st.tokens.size() ? st.tokens[r.pos] : -1;
            r.ids.assign(ids.begin() + j * n_expert, ids.begin() + j * n_expert + st.k);
            lr.pending.push_back(std::move(r));
        }
        lr.seen += n_tokens;
        return true;
    }

    if (is_weights) {
        // [1, k, n_tokens]: the router probabilities of the selected experts, before renormalisation
        const int64_t n = ggml_nelements(t);
        if (t->type == GGML_TYPE_F32 && n == (int64_t) lr.pending.size() * st.k && ggml_is_contiguous(t)) {
            lr.w_raw.resize(n);
            ggml_backend_tensor_get(t, lr.w_raw.data(), 0, n * sizeof(float));
        }
        return true;
    }

    if (is_shared) {
        const int64_t n = ggml_nelements(t);
        std::vector<float> gate(n);
        if (n > 0 && t->type == GGML_TYPE_F32) {
            ggml_backend_tensor_get(t, gate.data(), 0, n * sizeof(float));
            flush_layer(st, il, lr, gate.data(), n);
        } else {
            flush_layer(st, il, lr, nullptr, 0);
        }
        return true;
    }

    return true;
}

static int meta_int(const llama_model * model, const char * suffix) {
    const int n = llama_model_meta_count(model);
    char key[256], val[64];
    const size_t ls = strlen(suffix);
    for (int i = 0; i < n; i++) {
        if (llama_model_meta_key_by_index(model, i, key, sizeof(key)) < 0) { continue; }
        const size_t lk = strlen(key);
        if (lk >= ls && strcmp(key + lk - ls, suffix) == 0 && strstr(key, "attention") == nullptr) {
            if (llama_model_meta_val_str_by_index(model, i, val, sizeof(val)) >= 0) { return atoi(val); }
        }
    }
    return 0;
}

static void set_tokens(llama_batch_ext * batch, const llama_token * tokens, int32_t n, llama_pos pos_0) {
    llama_batch_ext_clear(batch);
    for (int32_t i = 0; i < n; ++i) {
        const int32_t idx = llama_batch_ext_add_token(batch, 0, tokens[i]);
        const llama_pos pos = pos_0 + i;
        llama_batch_ext_set_pos(batch, idx, &pos);
    }
    // every token is an output: otherwise the last layer is computed for the final token only and its trace has gaps
    for (int32_t i = 0; i < n; ++i) {
        llama_batch_ext_set_output_logits(batch, i, true);
    }
}

int main(int argc, char ** argv) {
    std::setlocale(LC_NUMERIC, "C");

    // MOE_TRACE_OUT: CSV to write; MOE_TRACE_DOC: label for this run; MOE_TRACE_TEXT: file for the generated text
    const char * out_path  = getenv("MOE_TRACE_OUT");
    const char * doc_label = getenv("MOE_TRACE_DOC");
    const char * text_path = getenv("MOE_TRACE_TEXT");
    if (!out_path || !doc_label) {
        fprintf(stderr, "set MOE_TRACE_OUT and MOE_TRACE_DOC\n");
        return 2;
    }

    trace_state st;
    st.doc = doc_label;

    common_params params;
    common_init();
    if (!common_params_parse(argc, argv, params, LLAMA_EXAMPLE_COMMON)) {
        return 1;
    }

    llama_backend_init();
    llama_numa_init(params.numa);

    params.cb_eval           = cb_trace;
    params.cb_eval_user_data = &st;
    params.warmup            = false;

    auto llama_init = common_init_from_params(params);
    auto * model = llama_init->model();
    auto * ctx   = llama_init->context();
    if (model == nullptr || ctx == nullptr) {
        LOG_ERR("%s: failed to init\n", __func__);
        return 1;
    }

    const int n_expert      = meta_int(model, ".expert_count");
    const int n_expert_used = meta_int(model, ".expert_used_count");
    const int n_shared      = meta_int(model, ".expert_shared_count");
    st.k = n_expert_used;
    fprintf(stderr, "moe-trace: expert_count=%d expert_used_count=%d expert_shared_count=%d n_layer=%d\n",
            n_expert, n_expert_used, n_shared, llama_model_n_layer(model));
    if (n_expert <= 0 || n_expert_used <= 0) {
        fprintf(stderr, "moe-trace: the model reports no experts\n");
        return 3;
    }

    const llama_vocab * vocab = llama_model_get_vocab(model);
    std::vector<llama_token> prompt = common_tokenize(ctx, params.prompt, llama_vocab_get_add_bos(vocab), true);
    if (prompt.empty()) {
        fprintf(stderr, "moe-trace: empty prompt\n");
        return 1;
    }
    const int n_predict = params.n_predict > 0 ? params.n_predict : 128;
    st.n_prompt = (int64_t) prompt.size();
    st.tokens   = prompt;

    st.out = fopen(out_path, "w");
    if (!st.out) { perror("MOE_TRACE_OUT"); return 2; }
    FILE * text = text_path ? fopen(text_path, "w") : nullptr;

    auto sparams = llama_sampler_chain_default_params();
    llama_sampler * smpl = llama_sampler_chain_init(sparams);
    llama_sampler_chain_add(smpl, llama_sampler_init_greedy());

    llama_batch_ext * batch = llama_batch_ext_init(ctx);

    // prompt, in pieces of at most n_batch tokens
    const int n_batch = llama_n_batch(ctx);
    llama_pos n_pos = 0;
    for (size_t i = 0; i < prompt.size(); i += n_batch) {
        const int32_t n = (int32_t) std::min<size_t>(n_batch, prompt.size() - i);
        set_tokens(batch, prompt.data() + i, n, n_pos);
        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) {
            fprintf(stderr, "moe-trace: failed to process the prompt\n");
            return 1;
        }
        n_pos += n;
    }

    int n_gen = 0;
    const int64_t t0 = ggml_time_us();
    for (; n_gen < n_predict; n_gen++) {
        llama_token id = llama_sampler_sample(smpl, ctx, -1);
        if (llama_vocab_is_eog(vocab, id)) { break; }
        if (text) {
            char buf[256];
            const int n = llama_token_to_piece(vocab, id, buf, sizeof(buf), 0, true);
            if (n > 0) { fwrite(buf, 1, n, text); }
        }
        st.tokens.push_back(id);
        set_tokens(batch, &id, 1, n_pos);
        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) {
            fprintf(stderr, "moe-trace: failed to process a generated token\n");
            return 1;
        }
        n_pos += 1;
    }
    const double secs = (ggml_time_us() - t0) / 1e6;

    for (auto & kv : st.layers) { flush_layer(st, kv.first, kv.second, nullptr, 0); }
    fclose(st.out);
    if (text) { fclose(text); }

    fprintf(stderr, "moe-trace: doc=%s prompt_tokens=%lld generated=%d rows=%lld moe_layers=%zu gen_seconds=%.1f\n",
            st.doc.c_str(), (long long) st.n_prompt, n_gen, (long long) st.rows, st.layers.size(), secs);

    llama_batch_ext_free(batch);
    llama_sampler_free(smpl);
    llama_backend_free();
    return 0;
}
