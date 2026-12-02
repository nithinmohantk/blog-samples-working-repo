(()=>{const K=window.svgKit;const {head,foot,text}=K;
let a=head('EBS ','gp3a',' against gp3: where the bill crosses','Monthly cost of one volume at 3,000 IOPS and 125 MB/s, at the rates in the AWS pricing examples.');
const card=(x,y,w,h)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="10" fill="#16243A" stroke="#2A3E5C" stroke-width="1.5"/>';
// left: chart for a 1,000 GB volume
a+=card(48,126,700,520)+text(72,164,'A 1,000 GB volume, by how full it is',{size:21,bold:true,fill:'#FFFFFF'});
const X0=130,X1=710,Y0=560,Y1=210,maxY=100;const x=u=>X0+(X1-X0)*u/1000,y=c=>Y0-(Y0-Y1)*c/maxY;
for(const c of [0,20,40,60,80,100]){a+='<line x1="'+X0+'" y1="'+y(c)+'" x2="'+X1+'" y2="'+y(c)+'" stroke="#2A3E5C" stroke-width="1"/>'+text(X0-12,y(c)+5,'$'+c,{size:14,fill:'#C7D3E3',anchor:'end'})}
for(const u of [0,250,500,750,1000]){a+=text(x(u),Y0+24,(u===0?'0 GB of data':u.toLocaleString('en-US')+' GB'),{size:14,fill:'#C7D3E3',anchor:'middle'})}

const g=u=>Math.min(u,500)*0.08+Math.max(u-500,0)*0.06+22.5;
a+='<line x1="'+x(0)+'" y1="'+y(80)+'" x2="'+x(1000)+'" y2="'+y(80)+'" stroke="#7CC4FF" stroke-width="4"/>';
a+='<polyline points="'+[0,500,1000].map(u=>x(u)+','+y(g(u))).join(' ')+'" fill="none" stroke="#FF9900" stroke-width="4"/>';
a+='<circle cx="'+x(791.67)+'" cy="'+y(80)+'" r="8" fill="#FFFFFF"/>'+text(x(791.67)-12,y(80)-16,'break-even: 792 GB',{size:16,bold:true,fill:'#FFFFFF',anchor:'end'});
a+=text(x(20),y(80)-12,'gp3: $80 whatever it holds',{size:16,bold:true,fill:'#7CC4FF'});
a+=text(x(560),y(34),'gp3a starts at $22.50,',{size:16,bold:true,fill:'#FFB84D'})+text(x(560),y(34)+22,'the performance gp3 includes',{size:15,fill:'#FFE2A8'});
a+=text(72,626,'Left of the white dot gp3a is cheaper. Right of it, gp3 is.',{size:15,fill:'#DCE6F2'});
// right: rules
a+=card(788,126,540,520)+text(812,164,'gp3a is cheaper when the volume holds less than',{size:19,bold:true,fill:'#FFFFFF'});
const rows=[['250 GB','never','#FFC9C5'],['500 GB','219 GB (44%)','#FFE2A8'],['1,000 GB','792 GB (79%)','#FFE2A8'],['1,500 GB','1,458 GB (97%)','#B7F5C4'],['1,625 GB and up','any amount','#B7F5C4']];
a+=text(812,204,'Provisioned size',{size:15,fill:'#A9BBD1'})+text(1060,204,'Data on the volume',{size:15,fill:'#A9BBD1'});
rows.forEach((r,i)=>{const yy=244+i*46;a+='<line x1="812" y1="'+(yy-28)+'" x2="1304" y2="'+(yy-28)+'" stroke="#2A3E5C"/>'+text(812,yy,r[0],{size:19,fill:'#E6EDF5'})+text(1060,yy,r[1],{size:19,bold:true,fill:r[2]})});
a+=text(812,496,'What moves the line',{size:17,bold:true,fill:'#FFFFFF'});
a+=text(812,526,'gp3 includes 3,000 IOPS and 125 MB/s. gp3a bills them:',{size:15,fill:'#DCE6F2'})+text(812,548,'$22.50 a month, the price of 281 GB of gp3.',{size:15,fill:'#FFE2A8'});
a+=text(812,580,'Data past 500 GB on a gp3a volume costs $0.06 a GB,',{size:15,fill:'#DCE6F2'})+text(812,602,'against $0.08 on gp3.',{size:15,fill:'#DCE6F2'});
a+=foot('Rates from the worked examples on the Amazon EBS pricing page, 2 December 2026. The page names no Region for them.');
window.SVG_A=a;window.SVG_B=a;})();
