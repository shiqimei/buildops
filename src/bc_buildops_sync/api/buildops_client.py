"""BuildOps API client for GL account management."""

import os
from typing import Dict, List, Optional, Any
import requests
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

logger = structlog.get_logger()


class BuildOpsAPIError(Exception):
    """Base exception for BuildOps API errors."""
    pass


class BuildOpsTenant:
    """BuildOps tenant information."""
    
    def __init__(self, data: Dict[str, Any]):
        self.id = data.get("id")
        self.company_name = data.get("companyName", "").strip()
        self.account_name = data.get("accountName", "").strip()
        self.owner_name = data.get("ownerName", "").strip()
        self.email = data.get("email", "").strip()


class BuildOpsGLAccount:
    """BuildOps GL account representation."""
    
    def __init__(self, data: Dict[str, Any]):
        self.id = data.get("id")
        self.name = data.get("name", "").strip()
        self.account_number = data.get("accountNumber", "").strip()
        self.account_type = data.get("accountType", "").strip()
        self.is_active = data.get("isActive", True)
        self.accounting_ref_id = data.get("accountingRefId", "").strip()
        self.accounting_application = data.get("accountingApplication", "").strip()
        self.version = data.get("version", 0)
        self.tenant_id = data.get("tenantId", "").strip()


class BuildOpsClient:
    """Client for interacting with BuildOps API."""
    
    def __init__(self, base_url: str, tenant_id: str):
        """Initialize BuildOps client.
        
        Args:
            base_url: BuildOps API base URL
            tenant_id: BuildOps tenant ID
        """
        self.base_url = base_url.rstrip('/')
        self.tenant_id = tenant_id
        self._access_token: Optional[str] = None
        self.session = requests.Session()
        
        logger.info("BuildOpsClient initialized",
                   base_url=base_url,
                   tenant_id=tenant_id)
    
    def authenticate(self, client_id: str, client_secret: str) -> str:
        """Authenticate with BuildOps API using client credentials.
        
        Args:
            client_id: BuildOps client ID
            client_secret: BuildOps client secret
            
        Returns:
            Access token
            
        Raises:
            BuildOpsAPIError: If authentication fails
        """
        logger.info("Authenticating with BuildOps API")
        
        url = f"{self.base_url}/v1/auth/token"
        payload = {
            "clientId": client_id,
            "clientSecret": client_secret
        }
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "authorization": "123"  # As specified in API docs
        }
        
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            
            token_data = response.json()
            self._access_token = token_data.get("access_token")
            
            if not self._access_token:
                raise BuildOpsAPIError("No access token in response")
            
            logger.info("Successfully authenticated with BuildOps API")
            return self._access_token
            
        except requests.RequestException as e:
            logger.error("Failed to authenticate with BuildOps API", error=str(e))
            raise BuildOpsAPIError(f"Authentication failed: {e}")
    
    def _get_headers(self) -> Dict[str, str]:
        """Get headers for BuildOps API requests."""
        if not self._access_token:
            raise BuildOpsAPIError("No access token available. Call authenticate() first.")
        
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._access_token}",
            "authorization": "123",  # Required by BuildOps API
            "tenantId": self.tenant_id
        }
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
    )
    def get_tenant(self) -> BuildOpsTenant:
        """Get tenant information by ID.
        
        Returns:
            BuildOpsTenant object
            
        Raises:
            BuildOpsAPIError: If API call fails
        """
        logger.info("Fetching tenant information", tenant_id=self.tenant_id)
        
        url = f"{self.base_url}/v1/tenants/{self.tenant_id}"
        headers = self._get_headers()
        
        try:
            response = self.session.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            tenant_data = response.json()
            tenant = BuildOpsTenant(tenant_data)
            
            logger.info("Successfully fetched tenant information",
                       company_name=tenant.company_name,
                       account_name=tenant.account_name)
            
            return tenant
            
        except requests.RequestException as e:
            logger.error("Failed to fetch tenant information", 
                        tenant_id=self.tenant_id,
                        error=str(e))
            raise BuildOpsAPIError(f"Failed to fetch tenant: {e}")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
    )
    def create_gl_account(self, account_data: Dict[str, Any]) -> BuildOpsGLAccount:
        """Create a new GL account.
        
        Args:
            account_data: GL account data
            
        Returns:
            Created BuildOpsGLAccount
            
        Raises:
            BuildOpsAPIError: If API call fails
        """
        logger.info("Creating GL account", 
                   account_number=account_data.get("accountNumber"),
                   name=account_data.get("name"))
        
        url = f"{self.base_url}/v1/gl-account"
        headers = self._get_headers()
        
        try:
            response = self.session.post(url, json=account_data, headers=headers, timeout=30)
            response.raise_for_status()
            
            account = BuildOpsGLAccount(response.json())
            
            logger.info("Successfully created GL account",
                       account_id=account.id,
                       account_number=account.account_number)
            
            return account
            
        except requests.RequestException as e:
            logger.error("Failed to create GL account",
                        account_data=account_data,
                        error=str(e))
            raise BuildOpsAPIError(f"Failed to create GL account: {e}")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
    )
    def update_gl_account(self, account_id: str, account_data: Dict[str, Any]) -> BuildOpsGLAccount:
        """Update an existing GL account.
        
        Args:
            account_id: BuildOps GL account ID
            account_data: Updated GL account data (must include version)
            
        Returns:
            Updated BuildOpsGLAccount
            
        Raises:
            BuildOpsAPIError: If API call fails
        """
        logger.info("Updating GL account",
                   account_id=account_id,
                   version=account_data.get("version"))
        
        url = f"{self.base_url}/v1/gl-account/{account_id}"
        headers = self._get_headers()
        
        try:
            response = self.session.put(url, json=account_data, headers=headers, timeout=30)
            response.raise_for_status()
            
            account = BuildOpsGLAccount(response.json())
            
            logger.info("Successfully updated GL account",
                       account_id=account_id,
                       new_version=account.version)
            
            return account
            
        except requests.RequestException as e:
            if response.status_code == 409:
                logger.warning("Version conflict when updating GL account",
                             account_id=account_id,
                             provided_version=account_data.get("version"))
                raise BuildOpsAPIError(f"Version conflict: {e}")
            
            logger.error("Failed to update GL account",
                        account_id=account_id,
                        error=str(e))
            raise BuildOpsAPIError(f"Failed to update GL account: {e}")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
    )
    def get_gl_account(self, account_id: str) -> BuildOpsGLAccount:
        """Get GL account by ID.
        
        Args:
            account_id: BuildOps GL account ID
            
        Returns:
            BuildOpsGLAccount object
            
        Raises:
            BuildOpsAPIError: If API call fails
        """
        logger.debug("Fetching GL account", account_id=account_id)
        
        url = f"{self.base_url}/v1/gl-account/{account_id}"
        headers = self._get_headers()
        
        try:
            response = self.session.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            account = BuildOpsGLAccount(response.json())
            
            logger.debug("Successfully fetched GL account",
                        account_id=account_id,
                        account_number=account.account_number)
            
            return account
            
        except requests.RequestException as e:
            logger.error("Failed to fetch GL account",
                        account_id=account_id,
                        error=str(e))
            raise BuildOpsAPIError(f"Failed to fetch GL account: {e}")
    
    @classmethod
    def from_env(cls) -> 'BuildOpsClient':
        """Create BuildOpsClient instance from environment variables.
        
        Required environment variables:
        - BUILDOPS_BASE_URL: BuildOps API base URL
        - BUILDOPS_TENANT_ID: BuildOps tenant ID
        
        Returns:
            BuildOpsClient instance
            
        Raises:
            ValueError: If required environment variables are missing
        """
        required_vars = ["BUILDOPS_BASE_URL", "BUILDOPS_TENANT_ID"]
        missing_vars = [var for var in required_vars if not os.getenv(var)]
        
        if missing_vars:
            raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")
        
        return cls(
            base_url=os.getenv("BUILDOPS_BASE_URL"),
            tenant_id=os.getenv("BUILDOPS_TENANT_ID")
        )