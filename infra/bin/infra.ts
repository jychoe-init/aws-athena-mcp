#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { AthenaMcpStack } from '../lib/athena-mcp-stack';

const app = new cdk.App();

// Athena settings
const athenaS3OutputLocation = app.node.tryGetContext('athenaS3OutputLocation') as string | undefined;
const athenaWorkgroup = app.node.tryGetContext('athenaWorkgroup') as string | undefined;

if (!athenaS3OutputLocation && !athenaWorkgroup) {
  console.warn(
    'WARNING: Neither "athenaS3OutputLocation" nor "athenaWorkgroup" provided.\n' +
    'For deploy, pass at least one: -c athenaS3OutputLocation=s3://... or -c athenaWorkgroup=...'
  );
}

// S3 bucket ARN for IAM permissions (optional - not needed with Athena managed results)
let athenaResultsBucketArn: string | undefined = app.node.tryGetContext('athenaResultsBucketArn') as string | undefined;
if (!athenaResultsBucketArn && athenaS3OutputLocation) {
  const bucketName = athenaS3OutputLocation.replace('s3://', '').split('/')[0];
  athenaResultsBucketArn = `arn:aws:s3:::${bucketName}`;
}

const athenaTimeoutSeconds = app.node.tryGetContext('athenaTimeoutSeconds') ?? 25;

// Network settings (optional - creates new VPC if not provided)
const vpcId = app.node.tryGetContext('vpcId') as string | undefined;
const privateSubnetIdsStr = app.node.tryGetContext('privateSubnetIds') as string | undefined;
const privateSubnetIds = privateSubnetIdsStr ? privateSubnetIdsStr.split(',') : undefined;

new AthenaMcpStack(app, 'AthenaMcpStack', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  athenaS3OutputLocation,
  athenaResultsBucketArn,
  athenaWorkgroup,
  athenaTimeoutSeconds: Number(athenaTimeoutSeconds),
  vpcId,
  privateSubnetIds,
});
