(()=>{const G=window.G,P=window.PARTS=[];
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const N='https://aws.amazon.com/about-aws/whats-new/2026/11/';
const B=(u,t)=>'<strong>'+A(u,t)+'.</strong> ';
P.push(G.p('AWS re:Invent 2026 opened in Las Vegas on 30 November, and by the end of the first day the '+A('https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates','AWS news briefing')+' already listed more than forty launches. Lists of those launches by service category are easy to find, and AWS people publish good ones. This is a different kind of article. It sorts the launches by what an architect should do about them: adopt now, pilot, or watch. Then it asks two questions the announcements do not: what does each launch remove from an architecture, and what has AWS not told us yet.'));
P.push(G.p('It covers announcements up to the developer keynote on the evening of 30 November. The CEO keynote and the two after it have not happened as I write, and I will add their launches to the same three lists as they do.'));
P.push(IM(1,'AWS re:Invent 2026 launches sorted into adopt now, pilot and watch, up to the developer keynote of 30 November','The launches so far, sorted by what to do about them.'));

P.push(G.h2('Coverage'));
P.push(G.table(['Keynote','When (Las Vegas time)','In this review'],[
['Developer keynote','Monday 30 November, evening','Covered'],
['CEO keynote, Matt Garman','Tuesday 1 December, morning','To be added'],
['Data and AI keynote, Swami Sivasubramanian','Wednesday 2 December, morning','To be added'],
['Technology Innovations keynote','Thursday 3 December, morning','To be added']]));

P.push(G.h2('Sorting rules'));
P.push(G.p('A launch goes under <strong>Adopt now</strong> when it is generally available, its price is known or it costs nothing extra, and it can be reversed. It goes under <strong>Pilot</strong> when it is available or in open preview and worth a bounded trial, but something is unknown: a limit, a price, a failure mode. It goes under <strong>Watch</strong> when access is gated, the dates are in the future, or it only matters to a narrow set of workloads. "Preview" on AWS means no service level agreement and an interface that can change, so no preview is under Adopt.'));

P.push(G.h2('Adopt now'));
P.push(G.ul([
B(N+'aws-simplifies-tip-iam-analytics-and-storage/','Trusted identity propagation with IAM federation')+'The user\'s identity, with chosen attributes such as department, is attached to the IAM role session and carried through role and service hops. Access can be granted to a user, group or attribute, and CloudTrail records the person behind each request. It covers SageMaker, Lake Formation, Glue, EMR, Redshift, MWAA Serverless and S3 Access Grants, at no additional cost, and no longer needs IAM Identity Center. In most data platforms the audit trail ends at a shared role. This puts the individual back in it.',
B(N+'aws-glue-61-lower-costs-lineage-iceberg/','AWS Glue 6.1')+'Generally available, with Apache Spark 4.1.3, Python 3.14 and Graviton-based workers by default. AWS quotes up to 35% faster at up to 40% lower cost than Glue 6.0 on x86 workers of the same size. Every job now emits OpenLineage events to the Data Catalog on each table write, down to the column. Treat the percentages as a vendor benchmark, measure your own jobs, and check any native libraries they load before moving to Graviton.',
B(N+'ebs-adaptive-volumes/','EBS Adaptive Volumes')+'Two new volume types, gp3a and io2a, charge for the data stored and not the size provisioned, at the same per-GB rates, with TRIM on by default so the bill falls when data is deleted. AWS says up to 50% less than gp3 for volumes with more than 250 GB unused. Existing gp3 and io2 volumes convert without downtime. One detail to plan for: gp3a has no included baseline IOPS or throughput, so performance is provisioned and billed separately. AWS advises keeping gp3 for volumes under 250 GB, boot volumes among them.',
B(N+'amazon-s3-intelligent-tiering-default-storage-class/','S3 Intelligent-Tiering as a bucket default')+'A general purpose bucket can send objects uploaded without a storage class to Intelligent-Tiering instead of Standard. You set it per bucket, in all Regions. It fixes the bucket where nobody chose a class and everything sat in Standard for years. Read the monitoring charge and small-object rules on the pricing page before using it on buckets full of small or short-lived objects; the announcement does not cover them.',
B(N+'aws-backup-on-premises-self-managed-workloads/','AWS Backup for on-premises and self-managed workloads')+'A virtual appliance built with Cohesity runs on premises or in your VPC and backs up physical servers, NAS shares, VMware virtual machines, and Oracle and SQL Server databases under the same plans and vaults as AWS resources, with copies to a logically air-gapped vault. For a hybrid estate with two backup products and two sets of retention rules, this is one policy engine for both.',
B(N+'elastic-load-balancing-for-envoy-generally-available/','Elastic Load Balancing for Envoy')+'Generally available since 25 November in 14 Regions. A load balancer type that runs open source Envoy on dedicated instances and takes over upgrades, CVE patching and capacity across zones. Existing Envoy configuration, extensions and control planes come across as they are, and there is a provider for the Kubernetes Gateway API. If a platform team spends its time patching an Envoy fleet, cost this against that time.',
B(N+'ec2-t9g-instances-ga/','EC2 T9g on Graviton5')+'Generally available since 20 November in 12 Regions, in nano to medium sizes, with micro and small in the Free Tier. AWS quotes up to 45% better price performance than T4g. The obvious move for small Arm-ready services and development environments.']));

P.push(G.h2('Pilot'));
P.push(G.ul([
B(N+'amazon-cloudwatch-observations-preview/','CloudWatch Observations')+'Preview, no extra charge. CloudWatch learns the normal behaviour of each service and agent, groups related anomalies, ranks them by how much of the system is at risk and says where the problem probably started, with no thresholds to manage. Switch it on in a non-production account and replay your last three incidents against it. That tests the claim directly.',
B(N+'aws-iam-credential-broker-preview/','IAM Credential Broker')+'Public preview, all commercial Regions, no cost during the preview. Applications and agents get short-lived OAuth tokens and API keys for systems outside AWS, with Snowflake, Databricks, Salesforce, Azure and Google Cloud named, through one set of APIs and your existing identity provider. Long-lived secrets stay in the broker and out of code and environment variables. When an agent acts for a user it gets only that user\'s access. Every integration team has built a worse version of this.',
B(N+'ebs-multi-az-volumes','EBS multi-AZ volumes')+'gp3 and io2 volumes that write synchronously to a second Availability Zone you choose, with a recovery point objective of zero and failover by one API call. This is a serious change for single-instance databases and licensed software that cannot cluster. The announcement gives no figure for the write latency that synchronous replication adds and no recovery time. Measure both before it goes under a database.',
B(N+'amazon-s3-tables-direct-streaming-ingestion/','S3 Tables PutRows')+'Applications write rows straight into an Apache Iceberg table with one API call, in JSON or Avro. S3 Tables validates against the schema, writes Parquet and compacts, and rows can be queried about a minute later. The announcement states no throughput limits.',
B(N+'amazon-s3-supports-reading-parts-multipart-uploads/','S3 GetPart')+'Parts of a multipart upload can be read while the upload is still running. I covered it separately in <a href="https://www.dataa.dev/2026/11/30/amazon-s3-getpart-reading-multipart-upload-parts-in-progress/">Amazon S3 GetPart: Reading a Multipart Upload While It Is Still Arriving</a>.',
B(N+'agentcore-connections-preview/','AgentCore connections')+'Preview. An administrator sets up an external tool once and approves the actions agents may take; developers attach it without handling credentials, and AgentCore enforces the approved set on every call. The catalog includes GitHub, Atlassian, Stripe, PagerDuty, Linear and Zapier, plus public MCP endpoints. Private VPC targets are not supported this way.',
B(N+'reintroducing-aws-amplify-for-web-apps/','AWS Amplify, reintroduced')+'Hosting, a PostgreSQL database, sign-in and a generated data API in one service, live in nine Regions including Ireland and London. A free Basic plan covers up to 25 apps and 2 backends; above that it is one monthly plan with no per-seat fee and overages capped at a figure you set. It is built to be driven by coding agents, with private previews that get their own database and one-step rollback. Existing Amplify apps keep running unchanged. Pilot it for a new internal app; the paid prices are on the pricing page and not in the announcement.',
B('https://www.aboutamazon.com/news/aws/kiro-crew-shared-ai-agent-enterprise','Shared Kiro Crew')+'One agent workspace for a team, with shared memory, skills kept as files the team can edit, and scheduled duties such as reviewing every pull request. Each crew has its own identity, permissions and inference budget, every request is tied to the person who made it, and people still approve and merge. Kiro memory and policy-as-code management are generally available; the shared crew itself has no stated status or price.',
B(N+'multicloud-placement-advisor/','Multicloud Placement Advisor')+'An open source tool, Apache 2.0, that scores where a workload should run across providers from weighted priorities and answers about portability, keeping its reasoning for audit. Worth an hour for the method. Read the scoring before trusting the answer, as you would with any such tool published by one of the candidates.']));

P.push(G.h2('Watch'));
P.push(G.ul([
B('https://www.aboutamazon.com/news/aws/aws-project-c2-finds-bugs-ai-models-miss','Project C2')+'The most interesting engineering of the day. It reads code and documentation, infers what the system is meant to do, and tries to prove the code does it under every ordering of events, with language models writing the proofs. On 22 open source projects AWS reports more than 800 bugs, among them a lost-write path after a failed disk flush and a stale-leadership bug in a Raft-based store. Access is limited. If you own code with its own replication, locking or retry logic, apply.',
B(N+'bedrock-guardrails-stateful-guardrails-preview/','Stateful guardrails for Bedrock')+'Gated preview in two US Regions. Guardrails that judge a request against the system prompt and session history, catching attacks spread across turns or hidden in tool results, and a check on agent tool calls against threat intelligence. The right direction; single-message filters were never enough for agents.',
B(N+'announces-Amazon-EC2-at-the-edge-preview/','EC2 at the edge')+'Gated preview at four locations including Dublin: your own virtual edge network with BGP routing on a new M8iden-edge instance. For content delivery, real-time media and telco functions that sit in colocation today.',
B(N+'agentcore-payments-agentic-e-commerce/','AgentCore payments')+'Checkout inside a shopping agent with Stripe, PayPal and Amazon Pay, in five Regions. Every charge needs the buyer\'s approval, kept as a signed record the agent cannot change. Relevant if you sell online.',
B('https://www.aboutamazon.com/news/aws/aws-quick-ai-for-work','AWS Quick Docs, Sheets and Slides')+'AWS moves into the office suite: Docs in preview from December 2026, Sheets and Slides in January 2027, industry catalogs in preview now. No prices.']));

P.push(G.h2('What each launch replaces'));
P.push(G.p('A launch earns its place when it removes something you run today. This is the table I would take to a design review.'));
P.push(G.table(['Launch','What it can remove','What you still own'],[
['Identity propagation with IAM federation','Shared analytics roles; log joins to find who read a table','The attribute model and who maintains it'],
['Glue 6.1 lineage','A separately run lineage collector for Glue jobs','Lineage for everything that is not Glue'],
['EBS Adaptive Volumes','Right-sizing projects and shrink-and-migrate work on volumes','Provisioning IOPS and throughput deliberately'],
['EBS multi-AZ volumes','Block-level replication tools and some two-node clusters built only for durability','Failover: you decide when, and you test it'],
['AWS Backup for on-premises','A second backup product and its policy set','The appliance, its capacity and restore drills'],
['ELB for Envoy','An Envoy fleet, its patching and its scaling','Envoy configuration and the control plane'],
['IAM Credential Broker','OAuth plumbing and stored third-party secrets in each application','Policies at the identity provider'],
['S3 Tables PutRows','A delivery stream or small Flink job that only lands events in a table','Schema design; anything that transforms'],
['S3 GetPart','Client-side chunk-per-object upload protocols','Handling replaced, out-of-order and aborted parts'],
['CloudWatch Observations','Some hand-written alarms, eventually','The alarms you are required to have'],
['Amplify','A hosting vendor, a database vendor and an auth vendor for small apps','The exit plan']]));

P.push(G.h2('Unanswered questions'));
P.push(G.ul([
'<strong>EBS multi-AZ volumes:</strong> how much write latency does synchronous replication add, what is the recovery time, and does failover ever happen without the API call?',
'<strong>Amplify:</strong> is there a path from existing Amplify backends to the new PostgreSQL-based one, or are they two products under one name?',
'<strong>PutRows:</strong> what are the per-table throughput limits, and what does a producer see when a row fails schema validation?',
'<strong>Shared Kiro Crew:</strong> what does a crew\'s inference budget cost, and where is shared team memory stored?',
'<strong>CloudWatch Observations:</strong> what will it cost after the preview, when it has learned to read all your telemetry?',
'<strong>Project C2:</strong> which languages, and how much specification does it need before its inferred intent can be trusted?',
'<strong>S3 Intelligent-Tiering default:</strong> can an organisation set it once for every new bucket, or only bucket by bucket?']));
P.push(G.p('None of these is a criticism. They are the questions to carry into sessions this week and to your account team after it.'));

P.push(G.h2('Three themes'));
P.push(G.ul([
'<strong>Agents as governed principals.</strong> Kiro crews, AgentCore connections, AgentCore payments and the Credential Broker all give the agent its own identity, an approved set of actions, a budget or limit, and a record of who authorised what. AWS is settling on a control model, and it is one you can ask of any vendor.',
'<strong>Paying for what is used.</strong> Adaptive Volumes, the Intelligent-Tiering default, flat-rate Amplify with a spend cap, and the removal of the S3 Metadata live inventory fee all move cost closer to use and make the bill easier to predict.',
'<strong>AWS reaching past AWS.</strong> Backup for on-premises servers, a Glue catalog that reads Snowflake and Databricks, credentials for Azure and Google Cloud, a multicloud placement tool, compute at edge sites. The message to hybrid and multicloud customers has changed from "move it here" to "manage it from here".']));

P.push(G.h2('Regulated workloads'));
P.push(G.p('For healthcare and other regulated systems, three items deserve a line in the security review. Identity propagation makes access to data attributable to a person in CloudTrail, which is what audit of record access needs. The Credential Broker takes long-lived third-party secrets out of application configuration. And one change cuts the other way: '+A(N+'configurable-aws-sign-in-duration/','AWS Sign-In')+' now lets an administrator extend OAuth sign-in sessions for developers and agents to 90 days per user or role. The default does not change, and console sessions are not affected, but a long-lived session on a privileged role is a decision that belongs in a policy and not in one person\'s console click. Add a check for it.'));

P.push(G.h2('Recommendation'));
P.push(G.p('This week, do the items that cost little and can be undone. Run Compute Optimizer for volumes that would be cheaper on gp3a. List the buckets that have no storage class policy. Put identity propagation and Glue 6.1 on the data platform backlog with the audit requirement as the reason. Turn on CloudWatch Observations in a non-production account. Leave the rest until the keynotes are over; the CEO keynote usually changes the picture, and this list will change with it.'));

P.push(G.callout('note','HOW THIS WAS CHECKED','This review is based on reading the AWS re:Invent 2026 news briefing and the announcement pages linked from each item on 1 December 2026. Nothing here was tested: I did not run any of these services. Statuses, Regions, figures and prices are as the pages state them; cost and performance percentages are AWS claims, and where a page gave no status, limit or price I say so. The adopt, pilot and watch placements are my judgement. The S3 Metadata item is taken from the briefing page alone. The keynote days in the Coverage table come from published schedules, not from an AWS page I could open.'));
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates','AWS re:Invent 2026: AI innovations, AWS news and launches','The AWS news briefing with the full list of launches'),
G.ref(N+'aws-simplifies-tip-iam-analytics-and-storage/','Trusted identity propagation with IAM federation','User identity carried across analytics and storage services'),
G.ref(N+'aws-glue-61-lower-costs-lineage-iceberg/','AWS Glue 6.1','Spark 4.1.3, Graviton workers, lineage and system tables'),
G.ref(N+'ebs-adaptive-volumes/','EBS Adaptive Volumes','gp3a and io2a: billing by data stored'),
G.ref(N+'ebs-multi-az-volumes','EBS multi-AZ volumes','Synchronous replication to a second Availability Zone'),
G.ref(N+'aws-iam-credential-broker-preview/','IAM Credential Broker','Short-lived credentials for systems outside AWS, preview'),
G.ref(N+'amazon-cloudwatch-observations-preview/','CloudWatch Observations','Proactive incident detection, preview'),
G.ref(N+'elastic-load-balancing-for-envoy-generally-available/','Elastic Load Balancing for Envoy','Managed Envoy as a load balancer type'),
G.ref(N+'reintroducing-aws-amplify-for-web-apps/','Reintroducing AWS Amplify','Hosting, PostgreSQL, sign-in and a data API in one service'),
G.ref('https://www.aboutamazon.com/news/aws/aws-project-c2-finds-bugs-ai-models-miss','Project C2','Automated reasoning with language models for concurrency and distributed-systems bugs'),
G.ref('https://www.aboutamazon.com/news/aws/kiro-crew-shared-ai-agent-enterprise','Shared Kiro Crew','Team workspaces, memory, skills and governance'),
G.ref('https://www.dataa.dev/2026/11/30/amazon-s3-getpart-reading-multipart-upload-parts-in-progress/','Amazon S3 GetPart: Reading a Multipart Upload While It Is Still Arriving','The earlier article on GetPart')]));
window.HTML=P.join('\n\n');
})();
