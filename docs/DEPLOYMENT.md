# Deployment Guide

Step-by-step instructions to deploy ResearchPilot AI from zero. No prior AWS experience assumed.

## Prerequisites

1. **AWS account** with billing enabled (everything below fits the Free Tier).
2. **AWS CLI** — [install](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), then `aws configure`.
3. **AWS SAM CLI** — [install](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html).
4. **Python 3.12**.

## 1. Enable Amazon Bedrock model access

Bedrock models must be enabled once per account/region:

1. Open the **Amazon Bedrock** console (use `us-east-1` unless you have a reason not to).
2. Go to **Model access** → **Manage model access**.
3. Enable **Amazon Nova Micro** and save. Approval is instant for Amazon models.

## 2. Verify SES email addresses

SES starts in _sandbox mode_: both sender **and** recipient must be verified.

1. Open the **Amazon SES** console → **Verified identities** → **Create identity**.
2. Choose **Email address**, enter your sender address, confirm the verification email.
3. Repeat for the recipient address (skip if it's the same address).

## 3. Build and deploy

```bash
sam build
sam deploy --guided
```

When prompted:

| Prompt                         | Value                                                                   |
| ------------------------------ | ----------------------------------------------------------------------- |
| Stack Name                     | `researchpilot-ai`                                                      |
| AWS Region                     | `us-east-1` (must match Bedrock/SES setup)                              |
| SenderEmail                    | your verified sender                                                    |
| RecipientEmail                 | your verified recipient                                                 |
| UserInterests                  | comma-separated, e.g. `LLM agents,serverless computing,protein folding` |
| ScheduleExpression             | keep default `cron(0 7 * * ? *)` or adjust                              |
| Confirm changes / IAM creation | `y`                                                                     |

`--guided` saves your answers to `samconfig.toml`, so future deploys are just `sam build && sam deploy`.

## 4. Trigger a test run

Don't wait for tomorrow morning:

```bash
aws lambda invoke --function-name researchpilot-ai-agent --payload '{}' /tmp/out.json
cat /tmp/out.json
```

Check your inbox, then inspect the logs:

```bash
sam logs --stack-name researchpilot-ai --tail
```

## 5. Run tests locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
```

## Troubleshooting

| Symptom                              | Fix                                                           |
| ------------------------------------ | ------------------------------------------------------------- |
| `AccessDeniedException` from Bedrock | Model access not enabled in this region (step 1)              |
| `MessageRejected` from SES           | Sender/recipient not verified, or SES sandbox limits          |
| Empty email / few papers             | Broaden `UserInterests`; check CloudWatch for provider errors |
| `ValidationException` on model id    | Confirm `BedrockModelId` matches an enabled model             |

## Teardown

```bash
sam delete --stack-name researchpilot-ai
```
