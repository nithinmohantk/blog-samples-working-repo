(()=>{const K=window.svgKit;const {head,foot,text}=K;
let a=head('Amazon S3 ','GetPart','','Read a part of a multipart upload as soon as it arrives. Announced 29 November 2026.');
const box=(x,y,w,h,fill,stroke)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="10" fill="'+fill+'" stroke="'+stroke+'" stroke-width="1.5"/>';
// flow
const steps=[['Uploader','UploadPart 1, 2, 3 ...','#3A2E12','#FF9900','#FFE2A8'],['Amazon S3','PartUploaded event per part','#0B2A4A','#0073BB','#7CC4FF'],['Processor','GetPart: a part or a byte range','#12351F','#3FB950','#B7F5C4']];
steps.forEach((s,i)=>{const x=48+i*432;a+=box(x,126,416,104,s[2],s[3])+text(x+208,168,s[0],{size:24,bold:true,fill:s[4],anchor:'middle'})+text(x+208,202,s[1],{size:16,fill:'#DCE6F2',anchor:'middle'});if(i<2)a+=text(x+424,186,'→',{size:26,bold:true,fill:'#A9BBD1',anchor:'middle'})});
a+=box(48,250,620,376,'#16243A','#2A3E5C')+text(72,290,'What it gives you',{size:21,bold:true,fill:'#7CC4FF'});
['Reads during the upload and after it completes','200 for a full part, 206 for a byte range','Status header: IN_PROGRESS or COMPLETED','No change to the upload side','General purpose buckets, all AWS Regions','Needs s3:GetObject and s3:GetIncompleteUpload'].forEach((t,i)=>{a+='<circle cx="82" cy="'+(329+i*48)+'" r="5" fill="#3FB950"/>'+text(100,335+i*48,t,{size:17,fill:'#E6EDF5'})});
a+=box(708,250,620,376,'#16243A','#2A3E5C')+text(732,290,'What it does not cover',{size:21,bold:true,fill:'#FFC9C5'});
['Directory buckets and S3 on Outposts','Requests through S3 Access Points','Uploads started before 29 Nov 2026, 00:00 UTC','Uploads completed with gaps in part numbers','SSE-C, customer-provided keys','Archived objects after completion'].forEach((t,i)=>{a+='<circle cx="742" cy="'+(329+i*48)+'" r="5" fill="#F85149"/>'+text(760,335+i*48,t,{size:17,fill:'#E6EDF5'})});
a+=text(48,662,'While an upload is in progress, a part can still be replaced by a later UploadPart with the same number.',{size:16,fill:'#FFE2A8'});
a+=foot('From the AWS announcement and the GetPart API reference, read 30 November 2026. Not tested against an account.');
window.SVG_A=a;window.SVG_B=a;})();
