(()=>{const K=window.svgKit;const {head,foot,text}=K;
let a=head('AWS re:Invent 2026: ','adopt, pilot, watch','','Launches up to the Data and AI keynote of 2 December, sorted by what to do about them.');
const cols=[
['Adopt now','Generally available, price known, reversible','#12351F','#3FB950','#B7F5C4',['Identity propagation, IAM federation','AWS Glue 6.1','EBS Adaptive Volumes','S3 Intelligent-Tiering default','AWS Backup for on-premises','ELB for Envoy','EC2 T9g on Graviton5']],
['Pilot','Worth a bounded trial; something is unknown','#3A2E12','#D29922','#FFE2A8',['CloudWatch Observations','IAM Credential Broker','EBS multi-AZ volumes','S3 Tables PutRows','S3 GetPart','AgentCore connections','AWS Amplify, reintroduced','Shared Kiro Crew','Multicloud Placement Advisor','IAM agent and workload identity','AWS Greenlight','Athena powered by DuckDB','Amazon Ergo','Bedrock smart routing','AWS Assurance','Continuum for the supply chain','Aurora integration with S3 Tables','Aurora database branching','AWS Context']],
['Watch','Gated, future-dated or narrow','#0B2A4A','#0073BB','#7CC4FF',['Project C2','Stateful guardrails for Bedrock','EC2 at the edge','AgentCore payments','AWS Quick Docs, Sheets, Slides','Amazon Bedrock Gateway','Continuum for agents and threats','AWS WAF for AI endpoints','Nitro v7, Graviton5, Trainium4','Aurora data groups','Aurora MySQL cluster groups']]];
cols.forEach((c,i)=>{const x=48+i*432,w=416;
 a+='<rect x="'+x+'" y="126" width="'+w+'" height="504" rx="10" fill="#16243A" stroke="#2A3E5C" stroke-width="1.5"/>';
 a+='<rect x="'+x+'" y="126" width="'+w+'" height="70" rx="10" fill="'+c[2]+'" stroke="'+c[3]+'" stroke-width="2"/>'+text(x+20,158,c[0],{size:24,bold:true,fill:c[4]})+text(x+20,182,c[1],{size:14,fill:'#DCE6F2'});
 const step=Math.min(26,396/Math.max(1,c[5].length-1)),fs=step<24?15:16;c[5].forEach((t,j)=>{const y=222+j*step;a+='<circle cx="'+(x+26)+'" cy="'+(y-5)+'" r="5" fill="'+c[3]+'"/>'+text(x+44,y,t,{size:fs,fill:'#FFFFFF'})})});
a+=text(48,664,'Still to come: Technology Innovations keynote, 3 December.',{size:16,fill:'#FFE2A8'});
a+=foot('Placements are the author\'s judgement from AWS announcement pages read on 1 and 2 December 2026.');
window.SVG_A=a;window.SVG_B=a;})();
