(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='ebs-gp3a-cost-and-conversion';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const ol=a=>'<!-- wp:list {"ordered":true} -->\n<ol class="wp-block-list">'+a.map(i=>'<!-- wp:list-item -->\n<li>'+i+'</li>\n<!-- /wp:list-item -->').join('\n\n')+'</ol>\n<!-- /wp:list -->';
P.push(G.p('On 30 November 2026 AWS announced '+A('https://aws.amazon.com/about-aws/whats-new/2026/11/ebs-adaptive-volumes/','EBS Adaptive Volumes')+'. The general purpose type, gp3a, bills the data stored on a volume and not the size provisioned, at the same rate per GB as gp3. The announcement says up to 50% less than gp3 for volumes over 250 GB. It also says, in one sentence, that gp3a does not include the 3,000 IOPS and 125 MB/s that every gp3 volume gets with its storage.'));
P.push(G.p('That sentence decides most cases. This article prices it in, gives the break-even points, and reports a live conversion of a gp3 volume in Ireland. The conversion took 3 seconds and did not disturb a writer. It also left the volume storing, and so billing, 20 GiB for a file system that held 5.7 GiB, until the volume had been detached and attached again. The documentation states this and it is easy to miss.'));
P.push(IM(1,'Monthly cost of gp3 and gp3a for a 1,000 GB volume by data stored, and the break-even points by provisioned size','Break-even points at gp3 baseline performance, from the rates in the AWS pricing examples.'));

P.push(G.h2('Pricing Model Differences'));
P.push(G.table(['Item','gp3','gp3a'],[
['Storage billed on','Provisioned size','Data stored on the volume'],
['Storage rate','$0.08 per GB-month','$0.08 per GB-month for the first 500 GB of data on a volume, $0.06 above that'],
['IOPS','3,000 included, then $0.005 each','None included. $0.005 each, minimum 1,000'],
['Throughput','125 MB/s included, then $0.06 per MB/s','None included. $0.06 per MB/s, minimum 125'],
['TRIM','Off by default','On by default for new volumes'],
['Multi-AZ volume','Supported','Not supported']]));
P.push(G.p('The rates are the ones used in the worked examples on the '+A('https://aws.amazon.com/ebs/pricing/','Amazon EBS pricing page')+'. The page does not name a Region for them, so check the rate table for yours. The minimums are from the User Guide.'));
P.push(G.p('The performance that gp3 includes costs $22.50 a month on gp3a: 3,000 IOPS at $0.005 is $15.00, and 125 MB/s at $0.06 is $7.50. At $0.08 per GB that is the price of 281 GB of gp3 storage. A gp3a volume has to save more than that on storage before it is cheaper.'));

P.push(G.h2('Break-Even Analysis'));
P.push(G.p('With both volumes at 3,000 IOPS and 125 MB/s, the monthly difference comes down to three terms: what gp3 charges for empty space, what gp3a saves on data above 500 GB, and the $22.50.'));
P.push(G.table(['Provisioned size','gp3 per month','gp3a at 25% full','gp3a at 50% full','gp3a at 75% full','gp3a full','gp3a is cheaper below'],[
['250 GB','$20.00','$27.50','$32.50','$37.50','$42.50','never'],
['500 GB','$40.00','$32.50','$42.50','$52.50','$62.50','219 GB of data (44%)'],
['1,000 GB','$80.00','$42.50','$62.50','$77.50','$92.50','792 GB (79%)'],
['1,500 GB','$120.00','$52.50','$77.50','$100.00','$122.50','1,458 GB (97%)'],
['2,000 GB','$160.00','$62.50','$92.50','$122.50','$152.50','always'],
['4,000 GB','$320.00','$92.50','$152.50','$212.50','$272.50','always'],
['16,000 GB','$1,280.00','$272.50','$512.50','$752.50','$992.50','always']]));
P.push(G.ul([
'<strong>Under about 280 GB provisioned, gp3a cannot win.</strong> Even an empty volume costs $22.50 for performance, and gp3 charges less than that for the whole volume.',
'<strong>Between 280 GB and 1,625 GB it depends on empty space.</strong> gp3a is cheaper when the volume has more than about 281 GB unused, a little less once the data passes 500 GB.',
'<strong>Above 1,625 GB, gp3a is cheaper even when the volume is full,</strong> because of the lower rate on data past 500 GB.',
'<strong>Extra performance does not move the line.</strong> IOPS above 3,000 and throughput above 125 MB/s cost the same on both types.',
'<strong>Dropping to the gp3a minimum moves it a long way.</strong> At 1,000 IOPS and 125 MB/s the fixed cost is $12.50, the price of 156 GB. That only helps a volume that does not need 3,000 IOPS.']));
P.push(G.p('This agrees with the guidance in the User Guide, which says gp3 under 250 GiB, gp3a over 1.5 TiB, and gp3a in between when more than 250 GiB is typically unused. The model shows where those round numbers come from. It is two short functions:'));
P.push(G.code('python',`def gp3_month(provisioned_gb: float, iops: int = 3000, mbps: int = 125, r: Rates = RATES) -> float:
    """gp3 bills the provisioned size; 3,000 IOPS and 125 MB/s come with it."""
    if provisioned_gb <= 0:
        raise ValueError("provisioned_gb must be positive")
    return (provisioned_gb * r.gb_month
            + max(iops - r.gp3_free_iops, 0) * r.iops_month
            + max(mbps - r.gp3_free_mbps, 0) * r.mbps_month)


def gp3a_month(used_gb: float, iops: int = 3000, mbps: int = 125, r: Rates = RATES) -> float:
    """gp3a bills the data on the volume in two tiers, and every IOPS and MB/s provisioned."""
    if used_gb < 0:
        raise ValueError("used_gb cannot be negative")
    if iops < r.gp3a_min_iops or mbps < r.gp3a_min_mbps:
        raise ValueError(f"gp3a needs at least {r.gp3a_min_iops} IOPS and {r.gp3a_min_mbps} MB/s")
    storage = min(used_gb, r.tier_gb) * r.gb_month + max(used_gb - r.tier_gb, 0) * r.gb_month_over_tier
    return storage + iops * r.iops_month + mbps * r.mbps_month`));
P.push(G.mer(G.MF+`
flowchart TD
    A["Volume to assess"] --> B{"Multi-AZ volume<br>needed?"}
    B -->|Yes| G3["Stay on gp3"]
    B -->|No| C{"Provisioned size<br>under 280 GB?"}
    C -->|Yes| G3
    C -->|No| D{"1,625 GB<br>or larger?"}
    D -->|Yes| GA["Convert to gp3a"]
    D -->|No| E{"More than 281 GB<br>usually unused?"}
    E -->|Yes| GA
    E -->|No| G3
    classDef keep fill:#EBF8FF,stroke:#0073BB,stroke-width:2px,color:#004C74
    classDef move fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    classDef ask fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    class G3 keep
    class GA move
    class A,B,C,D,E ask`));

P.push(G.h2('Live Conversion Results'));
P.push(G.p('The test used a 100 GiB gp3 volume attached to a '+c('c7i.large')+' running Amazon Linux 2023, with an XFS file system. The instance wrote 20 GiB of random data, deleted 15 GiB of it, and kept a small writer running. Then one '+c('ModifyVolume')+' call changed the type to gp3a, with nothing else in the request.'));
P.push(G.table(['Observation','Result'],[
['Time until '+c('DescribeVolumes')+' showed gp3a','3 seconds in one run, 4 in another'],
['Writer on the mounted file system','No error or stall. Slowest single write in the 15 seconds around the change: 9.1 ms and 25.6 ms in the two runs, against 2 to 9 ms otherwise'],
['IOPS and throughput after the change','3,000 and 125 MiB/s, carried over and now billed'],
[c('TrimOnAttach')+' on the volume','Changed from disabled to enabled'],
[c('TrimState')+' on the attachment','Still disabled'],
[c('fstrim')+' after the change','Failed: the discard operation is not supported'],
['Modification state','Optimizing at 0% progress two and a half minutes later. A further change was accepted 24 minutes later in the other run']]));
P.push(G.p('The conversion itself is as quick and as quiet as AWS says. What follows it needs attention.'));

P.push(G.h2('TRIM Activation After Conversion'));
P.push(G.p('gp3a only stops billing for deleted data when the operating system sends TRIM for it, and a volume tells the operating system whether it accepts TRIM at the moment it is attached. A gp3 volume is attached with TRIM off. Converting it switches the volume setting on, but the existing attachment keeps what it was told. The User Guide says so: the change takes effect only after a one-time detach and reattach.'));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant O as Operator
    participant E as Amazon EBS
    participant I as Instance
    O->>E: ModifyVolume, type gp3a
    E-->>O: gp3a after 3 s, TrimOnAttach enabled
    I->>E: fstrim
    E-->>I: Discard not supported
    Note over E,I: Deleted data is still stored and billed
    O->>I: Unmount
    O->>E: Detach, then attach
    E-->>I: Volume now advertises TRIM
    I->>E: fstrim
    E-->>I: Trimmed`));
P.push(G.p('In the test the instance showed this plainly. Before the reattach, '+c('lsblk -D')+' reported a discard granularity of 0 for the device and '+c('fstrim')+' failed. After an unmount, a detach and an attach, which took about a minute, the same command reported 4K, '+c('fstrim')+' completed at once, and '+c('TrimState')+' read enabled. The file system held 5.7 GiB at that point, after holding 20.7 GiB before the delete.'));
P.push(G.callout('warning','DELETED DATA BILLING BEFORE REATTACH','A converted volume bills for every block ever written to it, deleted or not, until it has been detached, attached again and trimmed. On a volume with years of churn that can be most of the provisioned size, which removes the saving the conversion was for. A detach needs the file system unmounted, so plan a short maintenance window for each data volume. I did not test whether stopping and starting the instance has the same effect as a detach.'));

P.push(G.h2('Performance Settings at Conversion'));
P.push(G.ul([
'<strong>The converted volume keeps its IOPS and throughput.</strong> A default gp3 volume arrives on gp3a with 3,000 IOPS and 125 MiB/s, and the $22.50 starts. To pay less, lower the IOPS in the conversion request: a call with the type set to gp3a and 1,000 IOPS was accepted.',
'<strong>Values below the minimum are raised without an error.</strong> Creating a gp3a volume with 500 IOPS returned a volume with 3,000 IOPS, the default, not the 1,000 minimum. A request for 100 MiB/s returned 125. Modifying a gp3a volume to 500 IOPS was accepted with a target of 3,000. Read back what you got.',
'<strong>No second change while the first is optimizing.</strong> Two and a half minutes after the conversion, a request to lower the IOPS and a request to go back to gp3 were both refused with '+c('IncorrectModificationState')+'. An empty, unattached volume behaved differently: its conversion completed in 10 seconds and the next change was accepted straight away. So the wait depends on the data on the volume, and I did not measure how it scales. Set everything you want in the one conversion call.',
'<strong>Going back is possible.</strong> In the first run a change back to gp3 was accepted 24 minutes after the conversion.']));

P.push(G.h2('Consumed Storage Metric'));
P.push(G.p('AWS points to the CloudWatch metric '+c('VolumeConsumedBytes')+' for the amount a gp3a volume is storing. It does not behave like the other EBS metrics, which arrive every minute. It gave nothing during the runs. It reports one value per volume per hour, stamped on the hour, and the reading for 13:00 to 14:00 UTC was missing at 14:18 and present at 15:06.'));
P.push(G.table(['Volume','Hour of the reading','VolumeConsumedBytes'],[
['First run, data volume: 20 GiB written at 13:46, trimmed at 13:57','13:00','21,544,566,784 (20.07 GiB)'],
['The same volume, after the trim, until it was deleted at about 14:12','14:00','5,437,915,136 (5.06 GiB)'],
['Second run, data volume: written at 14:20, trimmed at 14:22','14:00','21,544,566,784 (20.07 GiB)'],
['gp3a volumes that were never written','13:00 and 14:00','0'],
['gp3 boot volume of the test instance','13:00 and 14:00','1,748,500,480 (1.63 GiB)']]));
P.push(G.p('Three things follow. The trim does reach the stored figure: 20.07 GiB became 5.06 GiB, close to the 5.7 GiB the file system reported with its own metadata. For an hour in which a trim runs, the reading is the higher figure, so the drop shows an hour later, and I cannot tell from one test how that hour is billed. And the metric exists for plain gp3 volumes too, which makes it the right input for the cost model: it counts every block that has been written and not released, where '+c('df')+' leaves out deleted data that was never trimmed.'));

P.push(G.h2('Conversion Checklist'));
P.push(ol([
'List volumes with their provisioned size and their latest '+c('VolumeConsumedBytes')+' reading, which gp3 volumes already report. Leave out boot volumes and anything under about 280 GB, and anything that must become a Multi-AZ volume.',
'For each candidate, run the two functions above with your Region\'s rates and the IOPS and throughput the volume really needs. AWS Compute Optimizer gives the same kind of recommendation across an account.',
'Convert with one '+c('ModifyVolume')+' call that sets the type and the IOPS and throughput together. Read the result back.',
'In a maintenance window, unmount, detach and attach the volume, and confirm '+c('TrimState')+' is enabled on the attachment.',
'Run '+c('fstrim')+' once, and make sure '+c('fstrim.timer')+' is enabled. It is on by default in Amazon Linux 2023.',
'Check '+c('VolumeConsumedBytes')+' two hours later, when the first reading after the trim is in, and put an alarm on it against the provisioned size.']));

P.push(G.h2('Recommendation'));
P.push(G.p('gp3a is a real saving for large data volumes that are sized for growth, and for anything over about 1.6 TB. It is a small loss for small volumes, so it should not become the default type in a template. Convert the large, part-empty volumes first, lower the IOPS in the same call where the workload allows it, and treat the reattach and the first trim as part of the conversion, not as a later tidy-up. This launch is in my '+A('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','re:Invent 2026 adopt, pilot and watch list')+'; '+A('https://www.dataa.dev/2026/12/02/ebs-multi-az-volumes-write-latency-failover-tested/','EBS multi-AZ volumes')+', announced the same day, cannot be combined with it.'));

P.push(G.p('<em>A note on testing: I ran the lab script from AWS CloudShell in eu-west-1 on 2 December 2026 with boto3 1.44.17, twice in full on a c7i.large with Amazon Linux 2023 and XFS, plus one short probe on an empty volume. Each timing was taken once or twice, so read them as observations, not benchmarks. The CloudWatch readings were taken after the volumes had been deleted. The cost model uses the rates in the worked examples on the AWS pricing page, which names no Region for them, and its eight tests pass; no volume ran long enough to appear on a bill, so nothing here is checked against an invoice. I did not test io2a, volumes larger than 100 GiB, how long optimizing takes as data grows, an instance stop and start as a substitute for the detach, ext4 or Windows guests, boot volumes, snapshots, or Compute Optimizer. Everything the script created was deleted when it finished.</em>'));
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/11/ebs-adaptive-volumes/','Amazon EBS announces Adaptive Volumes','The AWS announcement, 30 November 2026'),
G.ref('https://aws.amazon.com/ebs/pricing/','Amazon EBS pricing','The gp3 and gp3a rates and worked examples used in the cost model'),
G.ref('https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html','General Purpose SSD volumes','User Guide: gp3a minimums, billing tiers and the conversion from gp3'),
G.ref('https://docs.aws.amazon.com/ebs/latest/userguide/ebs-trim.html','TRIM support for Amazon EBS volumes','User Guide: TrimOnAttach, TrimState and the detach and reattach requirement'),
G.ref('https://docs.aws.amazon.com/ebs/latest/userguide/ebs-volume-types.html','Amazon EBS volume types','User Guide: limits and Regions for Adaptive Volumes'),
G.ref('https://aws.amazon.com/ebs/adaptive-volumes/','Amazon EBS Adaptive Volumes','Product page: when to choose gp3a'),
G.ref('https://www.dataa.dev/2026/12/02/ebs-multi-az-volumes-write-latency-failover-tested/','EBS Multi-AZ Volumes: What Synchronous Replication Costs in Write Latency','The other EBS launch of the week, tested'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The cost model with its tests, the lab script and the recorded output')]));
window.HTML=P.join('\n\n');
})();
