# Amazon Ergo 1.0: a first look

Companion code for the dataa.dev article "Amazon Ergo: An Introduction to Amazon's Open-Weight Coding Model".

One script, `first_look.py`, sends about a dozen requests to Amazon Ergo 1.0 on Amazon Bedrock through the Converse API and prints timings, token usage and cost.

## Run it

From AWS CloudShell, or anywhere with AWS credentials that may call `bedrock:InvokeModelWithResponseStream`:

```bash
pip install -q -U boto3
python3 first_look.py
```

It uses the global inference profile `global.amazon.ergo-1.0`. Ergo has no in-Region inference: the request may be processed in any commercial Region. Use `us.amazon.ergo-1.0` if it must stay in the United States. Do not send data that has to stay in another geography.

## What it does

- **A.** One request with no settings, and the usage block as returned.
- **B.** A one-word answer at each reasoning effort, to show what "always reasons" costs.
- **C.** A long answer three times, for time to first event and total time.
- **D.** A small coding task at two effort levels. The code that comes back is saved and run in a separate Python process with an empty environment, so it cannot see the session's AWS credentials. It is still model-written code; read the script before running it somewhere that matters.
- **E.** One tool definition and two questions, one that needs the tool and one that does not.

## Cost

About five cents for a full run at $1 and $3 per million tokens. Nothing is created in the account.

## What has been verified

`examples/run-2026-12-03.txt` is the output of one run from CloudShell in eu-west-1 on 3 December 2026 with boto3 1.44.18.

The script prints "output tokens/s after the first event". That figure turned out not to be useful, because the text arrives in a burst after the model has finished reasoning. Divide output tokens by the total time instead. The script is left as it ran.

Not verified: prompt caching, structured outputs, the OpenAI-compatible Responses and Chat Completions APIs, summarized reasoning, Turbo mode, large contexts, and self-hosting the weights. There is no CI because the script needs an AWS account with Bedrock access.
