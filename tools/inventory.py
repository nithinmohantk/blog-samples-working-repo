#!/usr/bin/env python3
"""Read-only inventory of resources that cost money or are easy to forget, across all enabled Regions.
Prints one line per resource: region | type | name | created | note. Makes no changes."""
import boto3, sys, concurrent.futures as cf, datetime as dt
from botocore.config import Config
from botocore.exceptions import ClientError, EndpointConnectionError
CFG = Config(retries={'max_attempts': 3, 'mode': 'standard'}, connect_timeout=5, read_timeout=20)
def d(x):
    return x.strftime('%Y-%m-%d') if isinstance(x, dt.datetime) else (str(x)[:10] if x else '-')
def tagname(tags):
    return next((t['Value'] for t in (tags or []) if t['Key'] == 'Name'), '')
def pages(client, op, key, **kw):
    try:
        for page in client.get_paginator(op).paginate(**kw):
            yield from page.get(key, [])
    except Exception as e:
        code = getattr(e, 'response', {}).get('Error', {}).get('Code', type(e).__name__)
        if code not in ('AccessDeniedException', 'UnrecognizedClientException', 'OptInRequired', 'AuthFailure', 'InvalidClientTokenId', 'EndpointConnectionError', 'UnknownEndpoint', 'ValidationException', 'UnsupportedOperation', 'InvalidAction'):
            yield {'_error': f'{op}: {code}'}
def region_scan(r):
    out = []
    def add(t, name, created='-', note=''):
        out.append((r, t, str(name), d(created), str(note)))
    def c(svc):
        return boto3.client(svc, region_name=r, config=CFG)
    def each(svc, op, key, fn, **kw):
        try:
            cl = c(svc)
        except Exception:
            return
        for it in pages(cl, op, key, **kw):
            if '_error' in it:
                add('ERROR', it['_error']); continue
            try: fn(it)
            except Exception as e: add('ERROR', f'{svc}.{op}: {type(e).__name__}')
    ec2 = c('ec2')
    for res in pages(ec2, 'describe_instances', 'Reservations'):
        for i in res.get('Instances', []):
            if i['State']['Name'] != 'terminated':
                add('ec2-instance', i['InstanceId'] + ' ' + tagname(i.get('Tags')), i['LaunchTime'], i['InstanceType'] + ' ' + i['State']['Name'])
    each('ec2', 'describe_volumes', 'Volumes', lambda v: add('ebs-volume', v['VolumeId'] + ' ' + tagname(v.get('Tags')), v['CreateTime'], f"{v['Size']}GiB {v['VolumeType']} {v['State']}"))
    each('ec2', 'describe_snapshots', 'Snapshots', lambda s: add('ebs-snapshot', s['SnapshotId'], s['StartTime'], f"{s['VolumeSize']}GiB {s.get('Description','')[:50]}"), OwnerIds=['self'])
    each('ec2', 'describe_images', 'Images', lambda s: add('ami', s['ImageId'] + ' ' + s.get('Name', ''), s.get('CreationDate')), Owners=['self'])
    each('ec2', 'describe_addresses', 'Addresses', lambda a: add('elastic-ip', a.get('PublicIp'), None, 'associated' if a.get('AssociationId') else 'UNASSOCIATED')) if False else None
    try:
        for a in ec2.describe_addresses().get('Addresses', []):
            add('elastic-ip', a.get('PublicIp'), None, 'associated' if a.get('AssociationId') else 'UNASSOCIATED')
    except Exception: pass
    each('ec2', 'describe_nat_gateways', 'NatGateways', lambda n: n['State'] != 'deleted' and add('nat-gateway', n['NatGatewayId'], n['CreateTime'], n['State']))
    each('ec2', 'describe_vpcs', 'Vpcs', lambda v: (not v.get('IsDefault')) and add('vpc (non-default)', v['VpcId'] + ' ' + tagname(v.get('Tags')), None, v['CidrBlock']))
    each('ec2', 'describe_vpc_endpoints', 'VpcEndpoints', lambda v: add('vpc-endpoint', v['VpcEndpointId'], v.get('CreationTimestamp'), v['ServiceName'].split('.')[-1] + ' ' + v['VpcEndpointType']))
    each('ec2', 'describe_transit_gateways', 'TransitGateways', lambda v: add('transit-gateway', v['TransitGatewayId'], v.get('CreationTime'), v['State']))
    each('ec2', 'describe_vpn_connections', 'VpnConnections', lambda v: v['State'] != 'deleted' and add('vpn-connection', v['VpnConnectionId'], None, v['State'])) if False else None
    each('elbv2', 'describe_load_balancers', 'LoadBalancers', lambda l: add('load-balancer', l['LoadBalancerName'], l['CreatedTime'], l['Type']))
    each('elb', 'describe_load_balancers', 'LoadBalancerDescriptions', lambda l: add('classic-elb', l['LoadBalancerName'], l['CreatedTime']))
    each('rds', 'describe_db_clusters', 'DBClusters', lambda x: add('rds-cluster', x['DBClusterIdentifier'], x.get('ClusterCreateTime'), f"{x['Engine']} {x.get('EngineVersion')} {x['Status']}"))
    each('rds', 'describe_db_instances', 'DBInstances', lambda x: add('rds-instance', x['DBInstanceIdentifier'], x.get('InstanceCreateTime'), f"{x['Engine']} {x['DBInstanceClass']} {x['DBInstanceStatus']}"))
    each('rds', 'describe_db_cluster_snapshots', 'DBClusterSnapshots', lambda x: x.get('SnapshotType') == 'manual' and add('rds-cluster-snapshot', x['DBClusterSnapshotIdentifier'], x.get('SnapshotCreateTime'), f"{x.get('AllocatedStorage')}GiB"))
    each('rds', 'describe_db_snapshots', 'DBSnapshots', lambda x: x.get('SnapshotType') == 'manual' and add('rds-snapshot', x['DBSnapshotIdentifier'], x.get('SnapshotCreateTime'), f"{x.get('AllocatedStorage')}GiB"))
    each('rds', 'describe_db_subnet_groups', 'DBSubnetGroups', lambda x: add('rds-subnet-group', x['DBSubnetGroupName']))
    each('eks', 'list_clusters', 'clusters', lambda x: add('eks-cluster', x))
    each('ecs', 'list_clusters', 'clusterArns', lambda x: add('ecs-cluster', x.split('/')[-1]))
    each('ecr', 'describe_repositories', 'repositories', lambda x: add('ecr-repo', x['repositoryName'], x.get('createdAt')))
    each('lambda', 'list_functions', 'Functions', lambda x: add('lambda', x['FunctionName'], x.get('LastModified'), x.get('Runtime', 'image')))
    each('dynamodb', 'list_tables', 'TableNames', lambda x: add('dynamodb-table', x))
    each('kinesis', 'list_streams', 'StreamNames', lambda x: add('kinesis-stream', x))
    each('firehose', 'list_delivery_streams', 'DeliveryStreamNames', lambda x: add('firehose-stream', x)) if False else None
    try:
        for x in c('firehose').list_delivery_streams(Limit=100).get('DeliveryStreamNames', []): add('firehose-stream', x)
    except Exception: pass
    each('glue', 'get_databases', 'DatabaseList', lambda x: add('glue-database', x['Name'], x.get('CreateTime')))
    each('glue', 'get_crawlers', 'Crawlers', lambda x: add('glue-crawler', x['Name'], x.get('CreationTime')))
    each('glue', 'get_jobs', 'Jobs', lambda x: add('glue-job', x['Name'], x.get('CreatedOn')))
    each('opensearch', 'list_domain_names', 'DomainNames', lambda x: add('opensearch-domain', x['DomainName'])) if False else None
    try:
        for x in c('opensearch').list_domain_names().get('DomainNames', []): add('opensearch-domain', x['DomainName'])
        for x in c('opensearchserverless').list_collections().get('collectionSummaries', []): add('opensearch-serverless', x['name'])
    except Exception: pass
    each('elasticache', 'describe_cache_clusters', 'CacheClusters', lambda x: add('elasticache', x['CacheClusterId'], x.get('CacheClusterCreateTime'), x['CacheNodeType']))
    each('elasticache', 'describe_serverless_caches', 'ServerlessCaches', lambda x: add('elasticache-serverless', x['ServerlessCacheName'], x.get('CreateTime')))
    each('redshift', 'describe_clusters', 'Clusters', lambda x: add('redshift-cluster', x['ClusterIdentifier'], x.get('ClusterCreateTime')))
    each('redshift-serverless', 'list_workgroups', 'workgroups', lambda x: add('redshift-serverless', x['workgroupName'], x.get('creationDate')))
    each('sagemaker', 'list_endpoints', 'Endpoints', lambda x: add('sagemaker-endpoint', x['EndpointName'], x.get('CreationTime'), x['EndpointStatus']))
    each('sagemaker', 'list_notebook_instances', 'NotebookInstances', lambda x: add('sagemaker-notebook', x['NotebookInstanceName'], x.get('CreationTime'), x['NotebookInstanceStatus']))
    each('sagemaker', 'list_domains', 'Domains', lambda x: add('sagemaker-domain', x['DomainName'], x.get('CreationTime')))
    each('secretsmanager', 'list_secrets', 'SecretList', lambda x: add('secret', x['Name'], x.get('CreatedDate')))
    each('cloudformation', 'describe_stacks', 'Stacks', lambda x: add('cfn-stack', x['StackName'], x.get('CreationTime'), x['StackStatus']))
    each('logs', 'describe_log_groups', 'logGroups', lambda x: add('log-group', x['logGroupName'], dt.datetime.fromtimestamp(x['creationTime'] / 1000), f"{x.get('storedBytes', 0) // 1024}KiB"))
    each('sqs', 'list_queues', 'QueueUrls', lambda x: add('sqs-queue', x.split('/')[-1]))
    each('sns', 'list_topics', 'Topics', lambda x: add('sns-topic', x['TopicArn'].split(':')[-1]))
    each('events', 'list_rules', 'Rules', lambda x: (not x.get('ManagedBy')) and add('eventbridge-rule', x['Name'], None, x.get('State')))
    each('stepfunctions', 'list_state_machines', 'stateMachines', lambda x: add('state-machine', x['name'], x.get('creationDate')))
    each('apigateway', 'get_rest_apis', 'items', lambda x: add('api-gateway-rest', x['name'], x.get('createdDate')))
    each('apigatewayv2', 'get_apis', 'Items', lambda x: add('api-gateway-http', x['Name'], x.get('CreatedDate')))
    each('kms', 'list_aliases', 'Aliases', lambda x: (not x['AliasName'].startswith('alias/aws/')) and add('kms-alias (customer key)', x['AliasName'], x.get('CreationDate')))
    each('bedrock', 'list_guardrails', 'guardrails', lambda x: add('bedrock-guardrail', x['name'], x.get('createdAt')))
    each('bedrock-agent', 'list_agents', 'agentSummaries', lambda x: add('bedrock-agent', x['agentName'], x.get('updatedAt')))
    each('bedrock-agent', 'list_knowledge_bases', 'knowledgeBaseSummaries', lambda x: add('bedrock-kb', x['name'], x.get('updatedAt')))
    each('s3tables', 'list_table_buckets', 'tableBuckets', lambda x: add('s3-table-bucket', x['name'], x.get('createdAt')))
    each('athena', 'list_work_groups', 'WorkGroups', lambda x: x['Name'] != 'primary' and add('athena-workgroup', x['Name'], x.get('CreationTime')))
    each('efs', 'describe_file_systems', 'FileSystems', lambda x: add('efs', x['FileSystemId'] + ' ' + (x.get('Name') or ''), x.get('CreationTime')))
    each('memorydb', 'describe_clusters', 'Clusters', lambda x: add('memorydb', x['Name']))
    each('dsql', 'list_clusters', 'clusters', lambda x: add('aurora-dsql', x.get('identifier')))
    each('kafka', 'list_clusters_v2', 'ClusterInfoList', lambda x: add('msk', x['ClusterName'], x.get('CreationTime')))
    return out
def main():
    sts = boto3.client('sts'); acct = sts.get_caller_identity()['Account']
    regions = sorted(x['RegionName'] for x in boto3.client('ec2', region_name='us-east-1').describe_regions()['Regions'])
    only = sys.argv[1:]
    if only: regions = [r for r in regions if r in only]
    rows = []
    with cf.ThreadPoolExecutor(8) as ex:
        for res in ex.map(region_scan, regions): rows += res
    s3 = boto3.client('s3')
    for b in s3.list_buckets().get('Buckets', []):
        rows.append(('global', 's3-bucket', b['Name'], d(b['CreationDate']), ''))
    iam = boto3.client('iam')
    for role in pages(iam, 'list_roles', 'Roles'):
        if '_error' in role or role['Path'].startswith('/aws-service-role/') or role['Path'].startswith('/service-role/'): continue
        rows.append(('global', 'iam-role', role['RoleName'], d(role['CreateDate']), ''))
    for u in pages(iam, 'list_users', 'Users'):
        if '_error' not in u: rows.append(('global', 'iam-user', u['UserName'], d(u['CreateDate']), ''))
    try:
        for b in boto3.client('budgets', region_name='us-east-1').describe_budgets(AccountId=acct).get('Budgets', []):
            rows.append(('global', 'budget', b['BudgetName'], '-', f"{b['BudgetLimit']['Amount']} {b['BudgetLimit']['Unit']}"))
    except Exception: pass
    rows.sort(key=lambda r: (r[1], r[0], r[3], r[2]))
    print(f'regions scanned: {len(regions)}; resources listed: {len(rows)}')
    for r in rows: print(' | '.join(r))
if __name__ == '__main__':
    main()
