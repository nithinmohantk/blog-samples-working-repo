(()=>{const K=window.svgKit;const {head,foot,text}=K;
let a=head('HorizonDB ','against',' PostgreSQL flexible server','Same engine, same 100,000 vectors, same client. Sweden Central, two vCores per node, zone-redundant.');
const card=(x,y,w,h)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="10" fill="#16243A" stroke="#2A3E5C" stroke-width="1.5"/>';
a+=card(48,126,1280,520);
const cols=[72,620,880,1110];
a+=text(cols[1],166,'Flexible server',{size:19,bold:true,fill:'#FFFFFF'})+text(cols[2],166,'HorizonDB',{size:19,bold:true,fill:'#FFFFFF'});
const rows=[['Seconds without a successful write during failover','34 to 37 s','9 to 10 s','#3FB950'],['Acknowledged writes lost','none','none',''],['HNSW recall at ef_search 40, unfiltered','0.988','0.978',''],['HNSW server time, unfiltered','0.73 ms','0.63 ms',''],['Filtered HNSW, iterative scan off: rows of 10','0.9','0.9','#F85149'],['Filtered HNSW, relaxed_order: recall','0.992','0.985',''],['DiskANN recall, filtered and unfiltered','0.999 to 1.000','1.000',''],['max_connections on 2 vCores','859','128','#D29922'],['Compute per vCore-hour, 8 GiB per vCore','EUR 0.117','EUR 0.183','#D29922']];
rows.forEach((r,i)=>{const y=212+i*46;a+=text(cols[0],y,r[0],{size:17,fill:'#E6EDF5'})+text(cols[1],y,r[1],{size:17,bold:true,fill:'#A9BBD1'});
 if(r[3]){a+='<rect x="'+(cols[2]-12)+'" y="'+(y-23)+'" width="170" height="34" rx="6" fill="'+r[3]+'"/>'+text(cols[2]+73,y,r[2],{size:16,bold:true,fill:'#0C1727',anchor:'middle'});if(r[3]==='#F85149'){a+='<rect x="'+(cols[1]-12)+'" y="'+(y-23)+'" width="170" height="34" rx="6" fill="#F85149"/>'+text(cols[1]+73,y,r[1],{size:16,bold:true,fill:'#0C1727',anchor:'middle'})}}
 else a+=text(cols[2],y,r[2],{size:17,bold:true,fill:'#A9BBD1'})});
a+=text(cols[3],212,'about 4x faster',{size:16,fill:'#FFE2A8'})+text(cols[3],396,'same trap on both',{size:16,fill:'#FFE2A8'})+text(cols[3],534,'plan a pooler',{size:16,fill:'#FFE2A8'})+text(cols[3],580,'about 56% more',{size:16,fill:'#FFE2A8'});
a+=foot('Query results from one run each; failover from two or three runs. Synthetic data, list prices.');
window.SVG_A=a;window.SVG_B=a;})();
