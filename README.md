# Business Central to BuildOps GL Account Sync

A Python-based integration that synchronizes General Ledger accounts from Dynamics 365 Business Central to BuildOps. This integration maintains one-way synchronization (BC → BuildOps) and runs on a scheduled basis to keep the Chart of Accounts aligned between the two systems.

## Features

- **One-way synchronization** from Business Central to BuildOps
- **Company matching** based on tenant information
- **Idempotent operations** using external reference IDs
- **Version conflict resolution** with automatic retry logic
- **Comprehensive error handling** with exponential backoff
- **State management** with local mapping files
- **Docker support** for containerized deployment
- **Kubernetes CronJob** configuration for scheduled runs
- **Structured logging** with detailed operation tracking

## Architecture

The sync application consists of several key components:

- **Authentication**: Azure AD client credentials flow for Business Central API access
- **API Clients**: Separate clients for Business Central and BuildOps APIs
- **Account Mapper**: Transforms Business Central accounts to BuildOps format
- **State Manager**: Tracks account mappings and versions locally
- **Synchronizer**: Main orchestration engine for the sync process

## Prerequisites

### Business Central Setup

1. **Azure AD App Registration**:
   - Create an Azure AD application for service-to-service authentication
   - Configure API permissions for Business Central
   - Generate client secret

2. **Business Central API Access**:
   - Ensure Business Central APIs are enabled
   - Configure proper permissions for the Azure AD application
   - Obtain the correct API base URL for your environment

### BuildOps Setup

1. **API Credentials**:
   - Obtain BuildOps client ID and client secret
   - Identify your BuildOps tenant ID
   - Ensure proper API access permissions

## Installation

### Local Installation

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd bc-buildops-sync
   ```

2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Copy the environment template and configure:
   ```bash
   cp .env.example .env
   # Edit .env with your actual configuration values
   ```

4. Run the sync:
   ```bash
   python run_sync.py
   ```

### Docker Installation

1. Build the Docker image:
   ```bash
   docker build -t bc-buildops-sync .
   ```

2. Create environment file:
   ```bash
   cp .env.example .env
   # Configure .env with your values
   ```

3. Run with Docker Compose:
   ```bash
   docker-compose up
   ```

### Kubernetes Deployment

1. Update the ConfigMap and Secret in `k8s-cronjob.yaml` with your configuration
2. Deploy to Kubernetes:
   ```bash
   kubectl apply -f k8s-cronjob.yaml
   ```

## Configuration

### Environment Variables

#### Required Variables

**Business Central Configuration:**
- `BC_TENANT_ID`: Azure AD tenant ID
- `BC_CLIENT_ID`: Azure AD application (client) ID  
- `BC_CLIENT_SECRET`: Azure AD client secret
- `BC_BASE_URL`: Business Central API base URL (e.g., `https://api.businesscentral.dynamics.com/v2.0/{tenant_id}/{environment_name}`)

**BuildOps Configuration:**
- `BUILDOPS_BASE_URL`: BuildOps API base URL (typically `https://public-api.live.buildops.com`)
- `BUILDOPS_TENANT_ID`: BuildOps tenant ID
- `BUILDOPS_CLIENT_ID`: BuildOps client ID
- `BUILDOPS_CLIENT_SECRET`: BuildOps client secret

#### Optional Variables

- `MAPPING_FILE_PATH`: Path to the mapping file (default: `mapping.json`)
- `LOG_LEVEL`: Logging level - DEBUG, INFO, WARNING, ERROR (default: `INFO`)
- `COMPANY_NAME_OVERRIDE`: Override company name for BC matching

### Account Type Mapping

The integration maps Business Central account categories to BuildOps account types:

| BC Account Category | BuildOps Account Type |
|-------------------|---------------------|
| Assets | asset |
| Liabilities | liability |
| Equity | equity |
| Income | income |
| Cost of Goods Sold | expense |
| Expense | expense |

## Synchronization Process

1. **Authentication**: Authenticate with both Business Central and BuildOps APIs
2. **Company Matching**: Retrieve BuildOps tenant info and find matching company in BC
3. **Account Fetching**: Retrieve all accounts from the matched BC company
4. **Change Detection**: Compare with local mapping file to identify new/changed accounts
5. **Synchronization**: Create new accounts or update existing ones in BuildOps
6. **State Update**: Update local mapping file with new versions and hashes
7. **Cleanup**: Remove mappings for accounts that no longer exist in BC

## Error Handling

The application implements comprehensive error handling:

- **Retry Logic**: Automatic retries with exponential backoff for transient errors
- **Version Conflicts**: Automatic resolution by refetching latest versions
- **Authentication Errors**: Detailed logging with retry on token expiration  
- **Rate Limiting**: Respects API rate limits with appropriate backoff
- **Company Matching Errors**: Clear error messages for matching failures

## Logging

The application uses structured logging with JSON output for easy parsing:

```json
{
  "timestamp": "2023-12-01T10:30:00.123456Z",
  "level": "info",
  "logger": "bc_buildops_sync.sync.synchronizer",
  "message": "Successfully created account in BuildOps",
  "bc_account_id": "12345678-1234-1234-1234-123456789012",
  "buildops_id": "buildops-account-id",
  "version": 1
}
```

## State Management

The application maintains a local mapping file (`mapping.json`) that tracks:

- Business Central account ID → BuildOps account ID relationships
- Account versions for conflict resolution
- Data hashes for change detection
- Last synchronization timestamps

This file should be persisted across runs to maintain synchronization state.

## Security Considerations

- All credentials are passed via environment variables
- Docker containers run with non-root user
- Secrets are managed separately in Kubernetes deployments
- API tokens are cached in memory only and refreshed as needed

## Monitoring and Observability

The application outputs detailed statistics after each run:

```json
{
  "accounts_created": 5,
  "accounts_updated": 12,
  "accounts_deactivated": 1,
  "accounts_skipped": 150,
  "errors": 0,
  "sync_start_time": "2023-12-01T10:30:00.000000Z",
  "sync_end_time": "2023-12-01T10:32:15.123456Z"
}
```

## Troubleshooting

### Common Issues

1. **Authentication Failures**:
   - Verify Azure AD app registration and permissions
   - Check client ID and secret validity
   - Ensure proper API permissions for Business Central

2. **Company Matching Issues**:
   - Verify company names match between BuildOps and BC
   - Use `COMPANY_NAME_OVERRIDE` if needed
   - Check available companies in Business Central

3. **Version Conflicts**:
   - The application automatically handles version conflicts
   - Check logs for detailed conflict resolution steps

4. **Rate Limiting**:
   - The application respects API rate limits automatically
   - Monitor logs for rate limiting messages

### Debug Mode

Run with debug logging for detailed troubleshooting:

```bash
LOG_LEVEL=DEBUG python run_sync.py
```

## Development

### Project Structure

```
src/
├── bc_buildops_sync/
│   ├── auth/
│   │   └── bc_auth.py          # Business Central authentication
│   ├── api/
│   │   ├── bc_client.py        # Business Central API client
│   │   └── buildops_client.py  # BuildOps API client
│   ├── sync/
│   │   ├── account_mapper.py   # Account mapping logic
│   │   ├── state_manager.py    # State management
│   │   └── synchronizer.py     # Main sync engine
│   ├── utils/
│   │   └── config.py           # Configuration management
│   └── main.py                 # Application entry point
└── run_sync.py                 # Convenience runner script
```

### Running Tests

```bash
# Install test dependencies
pip install pytest pytest-cov

# Run tests
pytest tests/ -v --cov=src/bc_buildops_sync
```

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For questions or issues:

1. Check the troubleshooting section above
2. Review application logs with debug level enabled
3. Create an issue with detailed error information and configuration (sanitized)