import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as ecr_assets from 'aws-cdk-lib/aws-ecr-assets';
import * as servicediscovery from 'aws-cdk-lib/aws-servicediscovery';
import * as apigatewayv2 from 'aws-cdk-lib/aws-apigatewayv2';

export interface AthenaMcpStackProps extends cdk.StackProps {
  athenaS3OutputLocation?: string;
  athenaResultsBucketArn?: string;
  athenaWorkgroup?: string;
  athenaTimeoutSeconds: number;
  vpcId?: string;
  privateSubnetIds?: string[];
}

export class AthenaMcpStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: AthenaMcpStackProps) {
    super(scope, id, props);

    // -----------------------------------------------------------
    // 1. VPC - use existing or create new
    // -----------------------------------------------------------
    let vpc: ec2.IVpc;
    if (props.vpcId) {
      vpc = ec2.Vpc.fromLookup(this, 'Vpc', { vpcId: props.vpcId });
    } else {
      vpc = new ec2.Vpc(this, 'Vpc', {
        maxAzs: 2,
        natGateways: 1,
        subnetConfiguration: [
          {
            cidrMask: 24,
            name: 'Public',
            subnetType: ec2.SubnetType.PUBLIC,
          },
          {
            cidrMask: 24,
            name: 'Private',
            subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS,
          },
        ],
      });
    }

    // Determine private subnets
    const privateSubnets = props.privateSubnetIds
      ? { subnets: props.privateSubnetIds.map((id, i) => ec2.Subnet.fromSubnetId(this, `ImportedSubnet${i}`, id)) }
      : { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS };

    // -----------------------------------------------------------
    // 2. ECS Cluster
    // -----------------------------------------------------------
    const cluster = new ecs.Cluster(this, 'Cluster', {
      vpc,
      containerInsightsV2: ecs.ContainerInsights.ENABLED,
    });

    // -----------------------------------------------------------
    // 3. CloudWatch Log Group
    // -----------------------------------------------------------
    const logGroup = new logs.LogGroup(this, 'LogGroup', {
      logGroupName: '/ecs/athena-mcp',
      retention: logs.RetentionDays.TWO_WEEKS,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // -----------------------------------------------------------
    // 4. IAM Task Role
    // -----------------------------------------------------------
    const taskRole = new iam.Role(this, 'TaskRole', {
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
    });

    taskRole.addToPolicy(
      new iam.PolicyStatement({
        actions: [
          'athena:StartQueryExecution',
          'athena:GetQueryExecution',
          'athena:GetQueryResults',
          'athena:GetQueryResultsStream',
          'athena:ListWorkGroups',
          'athena:GetWorkGroup',
        ],
        resources: ['*'],
      }),
    );

    // S3 read permissions for Athena source data (always needed)
    taskRole.addToPolicy(
      new iam.PolicyStatement({
        actions: [
          's3:GetObject',
          's3:GetBucketLocation',
          's3:ListBucket',
          's3:ListBucketMultipartUploads',
          's3:ListMultipartUploadParts',
        ],
        resources: ['*'],
      }),
    );

    // S3 write permissions only if custom S3 output location is provided
    if (props.athenaResultsBucketArn) {
      taskRole.addToPolicy(
        new iam.PolicyStatement({
          actions: ['s3:PutObject', 's3:DeleteObject'],
          resources: [`${props.athenaResultsBucketArn}/*`],
        }),
      );
    }

    taskRole.addToPolicy(
      new iam.PolicyStatement({
        actions: [
          'glue:GetDatabase',
          'glue:GetDatabases',
          'glue:GetTable',
          'glue:GetTables',
          'glue:GetPartitions',
        ],
        resources: ['*'],
      }),
    );

    // -----------------------------------------------------------
    // 5. IAM Execution Role
    // -----------------------------------------------------------
    const executionRole = new iam.Role(this, 'ExecutionRole', {
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName(
          'service-role/AmazonECSTaskExecutionRolePolicy',
        ),
      ],
    });

    // -----------------------------------------------------------
    // 6. Secrets Manager Secret - auto-generated API key
    // -----------------------------------------------------------
    const apiKeySecret = new secretsmanager.Secret(this, 'ApiKeySecret', {
      generateSecretString: {
        excludePunctuation: true,
        passwordLength: 32,
      },
    });

    apiKeySecret.grantRead(executionRole);

    // -----------------------------------------------------------
    // 7. Docker Image Asset
    // -----------------------------------------------------------
    const imageAsset = new ecr_assets.DockerImageAsset(this, 'ImageAsset', {
      directory: path.join(__dirname, '..', '..'),
    });

    // -----------------------------------------------------------
    // 8. Fargate Task Definition
    // -----------------------------------------------------------
    const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
      cpu: 256,
      memoryLimitMiB: 512,
      taskRole,
      executionRole,
    });

    const environment: Record<string, string> = {
      MCP_TRANSPORT: 'http',
      MCP_HOST: '0.0.0.0',
      MCP_PORT: '8000',
      AWS_REGION: this.region,
      ATHENA_TIMEOUT_SECONDS: String(props.athenaTimeoutSeconds),
    };

    if (props.athenaS3OutputLocation) {
      environment.ATHENA_S3_OUTPUT_LOCATION = props.athenaS3OutputLocation;
    }
    if (props.athenaWorkgroup) {
      environment.ATHENA_WORKGROUP = props.athenaWorkgroup;
    }

    taskDef.addContainer('McpContainer', {
      image: ecs.ContainerImage.fromDockerImageAsset(imageAsset),
      portMappings: [{ containerPort: 8000 }],
      environment,
      secrets: {
        MCP_API_KEY: ecs.Secret.fromSecretsManager(apiKeySecret),
      },
      logging: ecs.LogDrivers.awsLogs({
        logGroup,
        streamPrefix: 'mcp',
      }),
      healthCheck: {
        command: [
          'CMD-SHELL',
          'curl -f http://localhost:8000/health || exit 1',
        ],
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(5),
        retries: 3,
        startPeriod: cdk.Duration.seconds(60),
      },
    });

    // -----------------------------------------------------------
    // 9. Security Group
    // -----------------------------------------------------------
    const serviceSg = new ec2.SecurityGroup(this, 'ServiceSg', {
      vpc,
      description: 'Security group for Athena MCP Fargate service',
      allowAllOutbound: true,
    });

    serviceSg.addIngressRule(
      ec2.Peer.anyIpv4(),
      ec2.Port.tcp(8000),
      'Allow inbound on port 8000 from VPC Link',
    );

    // -----------------------------------------------------------
    // 10. Cloud Map Namespace (Private DNS for ECS service discovery)
    // -----------------------------------------------------------
    const namespace = new servicediscovery.PrivateDnsNamespace(
      this,
      'DnsNamespace',
      {
        name: 'athena-mcp.local',
        vpc,
      },
    );

    // -----------------------------------------------------------
    // 11. Fargate Service
    // -----------------------------------------------------------
    const fargateService = new ecs.FargateService(this, 'FargateService', {
      cluster,
      taskDefinition: taskDef,
      desiredCount: 1,
      vpcSubnets: privateSubnets,
      securityGroups: [serviceSg],
      cloudMapOptions: {
        cloudMapNamespace: namespace,
        name: 'athena-mcp',
        dnsRecordType: servicediscovery.DnsRecordType.SRV,
        containerPort: 8000,
      },
    });

    // -----------------------------------------------------------
    // 12. VPC Link for API Gateway
    // -----------------------------------------------------------
    const vpcLinkSubnets = props.privateSubnetIds
      ? props.privateSubnetIds
      : vpc.selectSubnets({ subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS }).subnetIds;

    const vpcLink = new apigatewayv2.CfnVpcLink(this, 'VpcLink', {
      name: 'athena-mcp-vpclink',
      subnetIds: vpcLinkSubnets,
      securityGroupIds: [serviceSg.securityGroupId],
    });

    // -----------------------------------------------------------
    // 13. API Gateway HTTP API
    // -----------------------------------------------------------
    const httpApi = new apigatewayv2.CfnApi(this, 'HttpApi', {
      name: 'athena-mcp-api',
      protocolType: 'HTTP',
    });

    const cloudMapService = fargateService.cloudMapService!;

    const integration = new apigatewayv2.CfnIntegration(
      this,
      'HttpApiIntegration',
      {
        apiId: httpApi.ref,
        integrationType: 'HTTP_PROXY',
        connectionType: 'VPC_LINK',
        connectionId: vpcLink.ref,
        integrationUri: cloudMapService.serviceArn,
        integrationMethod: 'ANY',
        timeoutInMillis: 30000,
        payloadFormatVersion: '1.0',
      },
    );

    new apigatewayv2.CfnRoute(this, 'HttpApiRoute', {
      apiId: httpApi.ref,
      routeKey: 'ANY /{proxy+}',
      target: `integrations/${integration.ref}`,
    });

    new apigatewayv2.CfnStage(this, 'HttpApiStage', {
      apiId: httpApi.ref,
      stageName: '$default',
      autoDeploy: true,
    });

    // -----------------------------------------------------------
    // 14. Stack Outputs
    // -----------------------------------------------------------
    new cdk.CfnOutput(this, 'McpEndpointUrl', {
      value: `https://${httpApi.ref}.execute-api.${this.region}.amazonaws.com`,
      description: 'The HTTPS URL of the MCP API endpoint',
    });

    new cdk.CfnOutput(this, 'ApiKeySecretArn', {
      value: apiKeySecret.secretArn,
      description: 'The ARN of the Secrets Manager secret containing the API key',
    });
  }
}
