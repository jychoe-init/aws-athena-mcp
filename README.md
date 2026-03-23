# AWS Athena MCP Server for DevOps Agent

> Forked from [ColeMurray/aws-athena-mcp](https://github.com/ColeMurray/aws-athena-mcp) and extended with Streamable HTTP transport, CDK deployment, and AWS DevOps Agent integration.

> For local MCP client usage (Claude Desktop, Cursor, etc.), see the [original repository](https://github.com/ColeMurray/aws-athena-mcp).

MCP (Model Context Protocol) server for AWS Athena, designed for remote deployment with [AWS DevOps Agent](https://aws.amazon.com/devops-agent/). Execute SQL queries, discover schemas, and manage query executions via Streamable HTTP with API Key authentication.

## Features

- **Streamable HTTP Transport** - MCP protocol over HTTPS for remote MCP clients
- **API Key Authentication** - ASGI middleware with timing-safe comparison (`hmac.compare_digest`)
- **CDK Deployment** - One-command deployment to ECS Fargate + API Gateway
- **Athena Managed Results** - No S3 bucket configuration needed with workgroup
- **Docker Ready** - Multi-stage Dockerfile (linux/amd64) for ECS Fargate

## Architecture

```
AWS DevOps Agent
  → API Gateway HTTP API (HTTPS, *.execute-api.amazonaws.com)
    → VPC Link
      → ECS Fargate (Streamable HTTP, port 8000)
        → AWS Athena / Glue Data Catalog
```

## AWS DevOps Agent Integration

Deploy as a remote MCP server using CDK (TypeScript).

### Prerequisites

```bash
# 1. Container runtime (CDK builds the Docker image)
docker --version          # Docker
# or
finch --version           # Finch → export CDK_DOCKER=finch

# 2. Node.js 18+
node --version

# 3. AWS CDK CLI
npm install -g aws-cdk

# 4. AWS credentials
aws sts get-caller-identity

# 5. CDK bootstrap (once per account+region, requires admin)
cdk bootstrap aws://ACCOUNT_ID/REGION
```

### Step 1: Deploy

```bash
cd infra
npm install
```

**Preview changes:**
```bash
npx cdk diff -c athenaWorkgroup=primary
```

**Deploy** (~10-15 min):
```bash
# With workgroup (Athena managed results, no S3 bucket needed)
npx cdk deploy -c athenaWorkgroup=primary

# With explicit S3 output location
npx cdk deploy -c athenaS3OutputLocation=s3://my-bucket/athena-results/

# With existing VPC
npx cdk deploy \
  -c athenaWorkgroup=primary \
  -c vpcId=vpc-0abc123def456 \
  -c privateSubnetIds=subnet-aaa,subnet-bbb
```

**Deployed resources:**

| Resource | Description |
|----------|-------------|
| VPC (or existing) | 2 AZ, NAT Gateway |
| ECS Fargate | MCP server container (256 CPU, 512 MiB) |
| API Gateway HTTP API | Public HTTPS endpoint |
| Secrets Manager | Auto-generated API Key (32 chars) |
| IAM Roles | Athena / S3 / Glue permissions |
| CloudWatch Logs | `/ecs/athena-mcp` (2 week retention) |
| Cloud Map (SRV) + VPC Link | API Gateway → ECS routing with port |

### Step 2: Verify Deployment

```
Outputs:
AthenaMcpStack.McpEndpointUrl = https://abc123.execute-api.us-east-1.amazonaws.com
AthenaMcpStack.ApiKeySecretArn = arn:aws:secretsmanager:us-east-1:123456789012:secret:xxx
```

```bash
# Retrieve API Key
aws secretsmanager get-secret-value \
  --secret-id <ApiKeySecretArn> \
  --query SecretString --output text

# Health check
curl https://<McpEndpointUrl>/health
# {"status": "healthy"}

# MCP endpoint test
curl -X POST https://<McpEndpointUrl>/mcp \
  -H "x-api-key: <API Key>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}'
```

### Step 3: Register MCP Server in DevOps Agent

1. Open [AWS DevOps Agent Console](https://console.aws.amazon.com/aidevops/)
2. **Capabilities** tab → **MCP Servers** → **Add**
3. Enter:
   - **Name**: `athena-mcp`
   - **Endpoint URL**: `<McpEndpointUrl>/mcp`
4. **Next** → Select **API Key** authentication
5. Enter:
   - **API Key Name**: `athena-mcp-key`
   - **Header Name**: `x-api-key`
   - **API Key Value**: (from Step 2)
6. **Submit**
7. **Agent Space** → **Capabilities** → **MCP Servers** → **Add** → select `athena-mcp` → allowlist tools

### CDK Context Parameters

**Athena** (at least one of `athenaS3OutputLocation` or `athenaWorkgroup` required):

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `athenaS3OutputLocation` | Conditional | - | S3 result path. Not needed with Athena managed results |
| `athenaWorkgroup` | Conditional | - | Athena workgroup |
| `athenaTimeoutSeconds` | No | `25` | Query timeout (capped for API Gateway 30s limit) |

**Network** (creates new VPC if not specified):

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `vpcId` | No | New VPC | Existing VPC ID |
| `privateSubnetIds` | No | VPC private subnets | Comma-separated subnet IDs |

### Cleanup

```bash
cd infra
npx cdk destroy
```

### Troubleshooting

| Issue | Solution |
|-------|----------|
| `cdk bootstrap` fails | Check credentials: `aws sts get-caller-identity` |
| Docker build fails | Ensure Docker/Finch running. Finch: `export CDK_DOCKER=finch` |
| ECS task fails to start | Check CloudWatch: `/ecs/athena-mcp` |
| Health check timeout | Verify Security Group port 8000, NAT Gateway status |
| API Key 401 | Re-check value: `aws secretsmanager get-secret-value`, header: `x-api-key` |
| Cloud Map no port | Ensure SRV DNS record type in Cloud Map service |

## Available Tools

| Tool | Description | Parameters |
|------|-------------|------------|
| `run_query` | Execute SQL queries against Athena | `database`, `query`, `max_rows` |
| `get_status` | Check query execution status | `query_execution_id` |
| `get_result` | Retrieve completed query results | `query_execution_id`, `max_rows` |
| `list_tables` | List all tables in a database | `database` |
| `describe_table` | Get detailed table schema | `database`, `table_name` |

## Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ATHENA_S3_OUTPUT_LOCATION` | Conditional | - | S3 result path (optional with workgroup) |
| `AWS_REGION` | No | `us-east-1` | AWS region |
| `ATHENA_WORKGROUP` | No | - | Athena workgroup |
| `ATHENA_TIMEOUT_SECONDS` | No | `60` | Query timeout (capped at 25s in HTTP mode) |
| `MCP_TRANSPORT` | No | `stdio` | `stdio` or `http` |
| `MCP_HOST` | No | `0.0.0.0` | HTTP bind address |
| `MCP_PORT` | No | `8000` | HTTP port |
| `MCP_API_KEY` | No | - | API key for authentication |

## Security

- **SQL Injection Protection** - Query validation blocks dangerous patterns (DROP, DELETE, etc.), 100KB size limit
- **API Key Authentication** - `x-api-key` header with `hmac.compare_digest`. `/health` excluded for ECS health checks
- **Streamable HTTP** - MCP protocol over HTTPS via API Gateway with TLS termination

## Development

```bash
git clone https://github.com/jychoe-init/aws-athena-mcp
cd aws-athena-mcp
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Support

- **Issues**: [GitHub Issues](https://github.com/jychoe-init/aws-athena-mcp/issues)
- **Discussions**: [GitHub Discussions](https://github.com/jychoe-init/aws-athena-mcp/discussions)
