(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='amazon-ergo-first-look';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const HF='https://huggingface.co/Amazon-FMR/Ergo';
const CARD='https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0.html';
P.push(G.p('Amazon released Ergo on 1 December 2026, during the CEO keynote at re:Invent. It is a language model built by Amazon for software engineering and agent workflows, and Amazon has published the weights. You can call it on Amazon Bedrock at $1 per million input tokens and $3 per million output tokens, or download it from Hugging Face and run it on your own hardware. I listed it under Pilot in my '+A('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','review of the re:Invent launches')+'. This article is the introduction that entry had no room for.'));
P.push(G.p('It covers what the model is, how to reach it, what the licence allows, and where the data goes. I also ran thirteen requests against it from Ireland, enough to put first numbers on three things the announcement leaves open: how long a request takes, what "always reasons" costs, and whether a small coding task and a tool call work first time.'));
P.push(IM(1,'Amazon Ergo 1.0 at a glance: model facts from the model card and first measurements from thirteen requests in eu-west-1','Model facts from Amazon, measurements from one short run on 3 December 2026.'));

P.push(G.h2('Model Overview'));
P.push(G.table(['Property','Value','Source'],[
['Developer','Amazon Frontier Model Research','Model card'],
['Release','1 December 2026, version 1.0','Model card'],
['Purpose','Software engineering and agent workflows; long-running tasks','Model card'],
['Architecture','Mixture-of-experts transformer; 1.1 trillion parameters, 55 billion active per token','Model card'],
['Context window','1,048,576 tokens','Model card'],
['Maximum output','131,072 tokens, reasoning included','Model card'],
['Input and output','Text only. No images, screenshots or diagrams','Model card'],
['Reasoning','Always on; effort can be set from low to max','Bedrock model card'],
['Knowledge cutoff','June 2026 on the model card, May 2026 on the Bedrock card','Both'],
['Weights','Published: 626 GB at 4-bit, 1.17 TB at 8-bit, 2.22 TB at 16-bit','Model card']]));
P.push(G.p('Two points in that table shape everything else. Ergo is a specialist: the model card says it was focused on coding and agent work and that you should expect lower relative scores on general knowledge and scientific reasoning. And it is text only, so an agent that has to read a screenshot or an architecture diagram needs another model for that step.'));

P.push(G.h2('Mixture-of-Experts Architecture'));
P.push(G.p('A dense model runs every parameter for every token. A mixture-of-experts model splits each layer into many smaller networks, the experts, and a router picks a few of them for each token. Ergo has 256 routed experts in each layer and uses 8 of them per token, plus one shared expert that always runs. That is how a model with 1.1 trillion parameters does the work of 55 billion per token.'));
P.push(G.mer(G.MF+`
flowchart TD
    A["Token enters a layer"] --> B["Router scores<br>256 experts"]
    B --> C["8 experts selected<br>for this token"]
    A --> D["1 shared expert,<br>always active"]
    C --> E["Outputs combined"]
    D --> E
    E --> F["Next layer:<br>a different 8 may be chosen"]
    classDef compute fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    classDef store fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    class A,B,E,F compute
    class C,D store`));
P.push(G.p('The consequence for anyone thinking of hosting it: compute per token is that of a mid-sized model, but all 1.1 trillion parameters have to sit in memory, because any expert may be chosen next. The smallest published checkpoint is 626 GB. The model card gives download sizes and quickstart commands for vLLM and SGLang, and no hardware requirement. Budget for a multi-GPU server with well over 626 GB of accelerator memory before treating "open weights" as "runs anywhere".'));

P.push(G.h2('Access Options'));
P.push(G.table(['Route','What you get','Notes'],[
['Amazon Bedrock','Managed inference through '+c('bedrock-runtime'),'Converse, InvokeModel, and OpenAI-compatible Responses and Chat Completions APIs'],
['Kiro and other coding tools','Ergo as the model behind an agent','The Bedrock guide has setup steps for OpenCode and Codex CLI; Claude Code needs a LiteLLM proxy'],
['Hugging Face','The weights, to run or fine-tune yourself','Three precisions; vLLM, SGLang or Transformers'],
['Turbo mode','Up to 2,200 output tokens a second on Trainium3SR','Limited preview, price not announced']]));
P.push(G.p('On Bedrock the model ID is '+c('amazon.ergo-1.0')+', but you cannot call it by that ID alone. In-Region inference is not supported in any Region. You use an inference profile: '+c('global.amazon.ergo-1.0')+', which may run the request in any commercial Region, or '+c('us.amazon.ergo-1.0')+', which keeps it in the United States. There is no European profile. I come back to what that means for regulated data below.'));
P.push(G.p('The Bedrock card lists streaming, prompt caching, client-side tool use, structured outputs, Guardrails, batch inference and a reasoning-effort setting as supported. Knowledge Bases, intelligent prompt routing and token counting are not. Fine-tuning on Bedrock is not mentioned; the card points to the open weights for customisation.'));

P.push(G.h2('First Request with the Converse API'));
P.push(G.p('This is the core of the function my test script uses, with its bookkeeping removed. It streams the response so that time to the first event can be measured, passes the reasoning effort as an additional model field, and reads token usage from the metadata event at the end of the stream. The client has a ten-minute read timeout, because a long answer at high effort can run for minutes before the first byte.'));
P.push(G.code('python',`
import time
import boto3
from botocore.config import Config

MODEL = "global.amazon.ergo-1.0"
client = boto3.session.Session().client(
    "bedrock-runtime", config=Config(read_timeout=600, retries={"max_attempts": 2}))


def ask(prompt, effort=None, max_tokens=8192, system=None, tools=None):
    """One streamed Converse call. Returns timings, usage, the text and any tool call."""
    request = {"modelId": MODEL,
               "messages": [{"role": "user", "content": [{"text": prompt}]}],
               "inferenceConfig": {"maxTokens": max_tokens}}
    if system:
        request["system"] = [{"text": system}]
    if effort:
        request["additionalModelRequestFields"] = {"reasoning_effort": effort}
    if tools:
        request["toolConfig"] = {"tools": tools}
    started = time.perf_counter()
    first_event = None
    text, tool_json, tool_name, usage, stop = [], [], None, {}, None
    for event in client.converse_stream(**request)["stream"]:
        now = time.perf_counter() - started
        if "contentBlockStart" in event:
            start = event["contentBlockStart"].get("start", {})
            if "toolUse" in start:
                tool_name = start["toolUse"]["name"]
        elif "contentBlockDelta" in event:
            delta = event["contentBlockDelta"]["delta"]
            first_event = first_event if first_event is not None else now
            if "text" in delta:
                text.append(delta["text"])
            elif "toolUse" in delta:
                tool_json.append(delta["toolUse"].get("input", ""))
        elif "messageStop" in event:
            stop = event["messageStop"].get("stopReason")
        elif "metadata" in event:
            usage = event["metadata"].get("usage", {})
    return {"total": time.perf_counter() - started, "first_event": first_event,
            "usage": usage, "stop": stop, "text": "".join(text),
            "tool": tool_name, "tool_input": "".join(tool_json)}`));
P.push(G.p('Keep '+c('maxTokens')+' generous. Reasoning counts against it, and the Bedrock card advises at least 8,192. A low cap can spend the whole budget on reasoning and return no answer.'));

P.push(G.h2('Request Path and Data Location'));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant A as Application in eu-west-1
    participant B as Bedrock endpoint, eu-west-1
    participant M as Ergo, Region chosen by the profile
    A->>B: Converse, global.amazon.ergo-1.0
    B->>M: Request routed across Regions
    M-->>B: Reasoning, then answer
    B-->>A: Stream and token usage`));
P.push(G.p('The application talks to the Bedrock endpoint in its own Region. The global profile then sends the request to whichever commercial Region has capacity, and the answer comes back the same way. AWS states that Ergo on Bedrock runs with zero data retention and zero operator access, and that prompts and outputs are not used for training. What it does not offer today is a guarantee that processing stays in the European Union.'));

P.push(G.h2('First Measurements'));
P.push(G.p('I ran the script once from AWS CloudShell in eu-west-1 on 3 December, through the global profile. Thirteen requests in five groups.'));
P.push(G.table(['Request','Reasoning effort','Time','Output tokens','Cost'],[
['Two-sentence explanation','default','2.2 s','410','$0.0013'],
['One-word reply','none','1.0 s','66','$0.0003'],
['One-word reply','low','1.2 s','64','$0.0003'],
['One-word reply','medium','1.0 s','43','$0.0002'],
['One-word reply','high','1.4 s','75','$0.0003'],
['One-word reply','max','1.2 s','49','$0.0002'],
['Design note of about 900 words, run 1','low','16.9 s','5,460','$0.0165'],
['Design note of about 900 words, run 2','low','14.3 s','4,622','$0.0140'],
['Design note of about 900 words, run 3','low','11.1 s','2,865','$0.0087'],
['Python function with its own tests','low','5.0 s','1,714','$0.0053'],
['Python function with its own tests','high','5.5 s','1,984','$0.0061'],
['Question that needs a tool','low','3.2 s','69','$0.0004'],
['Question that needs no tool','low','2.4 s','159','$0.0006']]));
P.push(G.p('The whole run used 1,384 input tokens and 17,580 output tokens and cost about five cents.'));

P.push(G.h2('Reasoning Token Overhead'));
P.push(G.p('The model card says Ergo always reasons, and that this uses more output tokens on simple tasks. The one-word reply shows the floor: 43 to 75 output tokens for an answer of one word, at every effort level. On a request this small the effort setting made no visible difference, and '+c('none')+' was accepted although the Bedrock card says it returns an error.'));
P.push(G.p('The long answer shows the other end. I asked for about 900 words, which is roughly 1,200 to 1,300 tokens of English. The three runs were billed 2,865, 4,622 and 5,460 output tokens at the lowest effort. I did not count the answer tokens separately, so the split is an estimate, but well over half of each bill was reasoning, and the amount varied by a factor of two between identical requests. The Converse stream returned no reasoning text, so you pay for it without seeing it. The Bedrock card lists summarized reasoning as a supported feature; I did not test it.'));
P.push(G.callout('warning','OUTPUT TOKEN BUDGETING','Estimate cost from measured output tokens, not from the length of the answer you expect. In this run the same prompt cost between $0.009 and $0.016. For a budget, sample your own prompts at the effort you plan to use and take the upper end.'));

P.push(G.h2('Latency and Streaming Behaviour'));
P.push(G.p('AWS quotes more than 400 output tokens a second for Ergo on Bedrock. Dividing output tokens by the whole request time, my three long answers came to 322, 324 and 258 tokens a second. The two figures measure different things: mine includes the wait before anything arrives, and I ran one session from one Region. Treat them as a first reading and not as a contradiction.'));
P.push(G.p('What surprised me was the shape of the stream. On the long answers nothing arrived for 7 to 16 seconds, and then the text came in a burst over 1 to 4 seconds. The model reasons first and writes afterwards. For a batch job or an agent step that does not matter. For a chat interface it means a blank screen for as long as a slower model would have taken to type the answer, so plan a progress indicator.'));

P.push(G.h2('Coding Task and Tool Use'));
P.push(G.p('I asked for a Python function that merges overlapping or touching integer intervals, with assert-based tests in the same file, and ran what came back in a separate process with an empty environment.'));
P.push(G.ul([
'<strong>At low effort,</strong> 38 lines came back in 5.0 seconds and the file failed one of its own assertions. I did not check whether the function or the test was wrong; either way the model shipped a file that did not pass.',
'<strong>At high effort,</strong> 34 lines came back in 5.5 seconds and every test passed. The cost difference was under a tenth of a cent.',
'<strong>Tool use worked on the first try.</strong> Given one tool and a question about an order, it called '+c('get_order_status')+' with '+c('{"order_number":"ORD-48213","include_history":true}')+', both arguments taken correctly from the sentence. Asked for the capital of Ireland with the same tool available, it answered directly and called nothing.']));
P.push(G.p('One task at two settings proves little. It does match the advice on the model card, which says first-attempt accuracy trails the strongest closed models and recommends letting an agent test its own changes. For Ergo, a loop that runs the tests and feeds failures back is part of the design, not an optimisation.'));

P.push(G.h2('Pricing'));
P.push(G.table(['Inference profile','Input','Output','Cache read','Cache write'],[
['Global','$1.00','$3.00','$0.03','$1.25'],
['United States','$1.10','$3.30','$0.033','$1.375']]));
P.push(G.p('Prices are per million tokens, from the Bedrock model card on 3 December. Batch and Flex tiers are listed at the same rate as Standard. Reasoning is billed as output. The cached-input rate is a thirtieth of the normal input rate, which matters for agents that resend a long system prompt and tool list on every step.'));

P.push(G.h2('Benchmark Position'));
P.push(G.p('The model card compares Ergo with seven other open-weight models on twelve benchmarks. Amazon ran most of them; the card marks the ones that come from independently run public leaderboards. A sample:'));
P.push(G.table(['Benchmark','Ergo','Kimi K3.1 Pro','GLM 5.3','Run by'],[
['FMR-Bench AI SWE','65.4','58.6','44.3','Amazon, internal benchmark'],
['FMR-Bench Ultra Long Horizon','20.5','13.1','9.7','Amazon, internal benchmark'],
['DeepSWE','74.2','77.9','69.5','Amazon'],
['Terminal-Bench 4.0','46.2','63.3','36.9','Amazon'],
['AutomationBench-AA','70.0','73.3','62.2','Independent leaderboard'],
['Briefcase-AA 1.1 (Elo)','1615','1672','1498','Independent leaderboard']]));
P.push(G.p('Read plainly: Ergo leads the open-weight field on Amazon\'s own benchmarks and is second to Kimi K3.1 Pro on most of the public ones in the card, including both independently run ones shown here. That is a respectable position for a first release, and it is not the top of the table. No vendor benchmark replaces twenty of your own tasks.'));

P.push(G.h2('Licence Terms'));
P.push(G.p('The weights come under the Amazon Ergo Open-Weights License. It is not an open source licence in the OSI sense, and it is more permissive than most model licences.'));
P.push(G.ul([
'<strong>Allowed, free of charge:</strong> run, deploy, fine-tune, modify, merge, redistribute and sell copies, including in commercial products.',
'<strong>Condition:</strong> include the licence with copies, and follow the acceptable use policy attached to it.',
'<strong>Model-as-a-service limit:</strong> a business that offers Ergo itself as a hosted model to third parties, and whose group revenue exceeds US$20 million in any twelve months, needs a separate agreement with Amazon. Internal use and using Ergo behind features of your own product are excluded from that clause.',
'<strong>Acceptable use:</strong> the policy says the model is not intended for people under 18 or for uses the EU AI Act classes as high-risk, and asks for guardrails, disclosure of risks to end users and human oversight of consequential decisions.']));
P.push(G.p('This is my reading of the licence text, not legal advice. Have your own counsel read it before you redistribute or host the model.'));

P.push(G.h2('Regulated Workloads'));
P.push(G.p('Three facts decide whether Ergo can go near regulated data, and all three are in the documents above.'));
P.push(G.ul([
'<strong>Processing location.</strong> On Bedrock there is a global profile and a United States profile, and no in-Region or European option. If your data must be processed in the EU, Ergo on Bedrock does not meet that today. Self-hosting the weights in your own Region does, at the cost of running a 626 GB model.',
'<strong>Intended use.</strong> The acceptable use policy excludes EU AI Act high-risk uses. Many clinical decision-support functions fall in that class. Using Ergo to write and review the software around such a system is a different matter from putting it in the clinical path, and the distinction needs to be written down.',
'<strong>Agent permissions.</strong> A coding agent that can run commands needs a sandbox and a least-privilege role whichever model drives it. Ergo\'s lower first-attempt accuracy makes the test loop and the human review of changes more important, not less.']));

P.push(G.h2('Recommendation'));
P.push(G.p('Ergo is worth a bounded trial if you run coding agents at volume and the model bill is the constraint, or if you need a capable model whose weights you hold. It is fast once it starts writing, cheap per token, and it handled a tool call cleanly. Its limits are stated by Amazon and visible in a short test: text only, reasoning you pay for on every request, first attempts that need checking, and no EU-only processing on Bedrock.'));
P.push(G.p('For a trial, take twenty to fifty tasks from your own backlog, run them at two effort levels with a test loop, and record three numbers for each: whether the result passed, output tokens billed, and seconds to the first byte. Compare the cost per passed task with the model you use now, not the price per token. And settle the processing-location question before the first real prompt, not after.'));
P.push(G.p('<em>A note on testing: I ran one script once from AWS CloudShell in eu-west-1 on 3 December 2026 with boto3 1.44.18, thirteen requests through the global inference profile. The first attempt was refused while AWS verified the account for Bedrock, and worked about twelve minutes later. Timings are from a single session and will vary. I did not separate reasoning tokens from answer tokens, did not test prompt caching, structured outputs, the OpenAI-compatible APIs, Turbo mode or a context anywhere near a million tokens, and did not download or self-host the weights. Model facts, prices and benchmark scores are Amazon\'s, from the model card, the licence and the Bedrock model card as they read on 3 December; the AWS announcement page would not open for me that day.</em>'));
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref(HF,'Amazon-FMR/Ergo on Hugging Face','The model card: architecture, limits, benchmarks and quickstart commands'),
G.ref(HF+'/blob/main/LICENSE.md','Amazon Ergo Open-Weights License','The licence and its acceptable use policy'),
G.ref(CARD,'Amazon Ergo 1.0 model card','Amazon Bedrock User Guide: model IDs, inference profiles, features and prices'),
G.ref('https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0-coding-tools.html','Use Amazon Ergo 1.0 with coding tools','Amazon Bedrock User Guide: OpenCode, Codex CLI and Claude Code setup'),
G.ref('https://aws.amazon.com/blogs/aws/aws-builds-for-more-ambitious-agents/','AWS builds for more ambitious agents','AWS News Blog, 1 December 2026: the launch in context'),
G.ref('https://docs.aws.amazon.com/bedrock/latest/userguide/cross-region-inference.html','Cross-Region inference in Amazon Bedrock','Amazon Bedrock User Guide: how geographic and global inference profiles route requests'),
G.ref('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','AWS re:Invent 2026: What to Adopt, Pilot and Watch','The earlier review that placed Ergo under Pilot'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The test script and its recorded output')]));
window.HTML=P.join('\n\n');
})();
