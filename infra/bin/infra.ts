#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { AthenaMcpStack } from '../lib/athena-mcp-stack';

const app = new cdk.App();

// Athena settings
const athenaWorkgroup = app.node.tryGetContext('athenaWorkgroup') as string | undefined;
if (!athenaWorkgroup) {
  console.warn(
    'WARNING: "athenaWorkgroup" not provided.\n' +
    'For deploy, pass: -c athenaWorkgroup=primary'
  );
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
  athenaWorkgroup,
  athenaTimeoutSeconds: Number(athenaTimeoutSeconds),
  vpcId,
  privateSubnetIds,
});
