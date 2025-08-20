"""Azure AD authentication for Business Central API access."""

import os
from typing import Dict, Optional
import msal
import structlog

logger = structlog.get_logger()


class BusinessCentralAuth:
    """Handles Azure AD authentication for Business Central API access."""
    
    def __init__(self, 
                 tenant_id: str,
                 client_id: str, 
                 client_secret: str,
                 bc_base_url: str):
        """Initialize Business Central authentication.
        
        Args:
            tenant_id: Azure AD tenant ID
            client_id: Azure AD application (client) ID
            client_secret: Azure AD client secret
            bc_base_url: Business Central base URL (e.g., https://api.businesscentral.dynamics.com/v2.0/{tenant_id}/{environment_name})
        """
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.bc_base_url = bc_base_url.rstrip('/')
        
        # Azure AD authority and scopes for Business Central
        self.authority = f"https://login.microsoftonline.com/{tenant_id}"
        self.scope = ["https://api.businesscentral.dynamics.com/.default"]
        
        # Initialize MSAL client
        self.app = msal.ConfidentialClientApplication(
            client_id=self.client_id,
            client_credential=self.client_secret,
            authority=self.authority
        )
        
        self._access_token: Optional[str] = None
        
        logger.info("BusinessCentralAuth initialized", 
                   tenant_id=tenant_id, 
                   client_id=client_id,
                   bc_base_url=bc_base_url)
    
    def get_access_token(self, force_refresh: bool = False) -> str:
        """Get a valid access token for Business Central API.
        
        Args:
            force_refresh: Whether to force token refresh
            
        Returns:
            Valid access token
            
        Raises:
            Exception: If unable to acquire token
        """
        if not force_refresh and self._access_token:
            return self._access_token
        
        logger.info("Acquiring access token for Business Central")
        
        # Try to acquire token from cache first
        accounts = self.app.get_accounts()
        if accounts:
            logger.debug("Attempting to acquire token silently from cache")
            result = self.app.acquire_token_silent(self.scope, account=accounts[0])
            if result and "access_token" in result:
                self._access_token = result["access_token"]
                logger.info("Token acquired silently from cache")
                return self._access_token
        
        # Acquire token using client credentials flow
        logger.debug("Acquiring token using client credentials flow")
        result = self.app.acquire_token_for_client(scopes=self.scope)
        
        if "access_token" not in result:
            error_desc = result.get("error_description", "Unknown error")
            error_code = result.get("error", "unknown_error")
            logger.error("Failed to acquire access token",
                        error=error_code,
                        error_description=error_desc)
            raise Exception(f"Unable to acquire access token: {error_desc}")
        
        self._access_token = result["access_token"]
        logger.info("Access token acquired successfully")
        return self._access_token
    
    def get_auth_headers(self) -> Dict[str, str]:
        """Get authentication headers for Business Central API requests.
        
        Returns:
            Dictionary containing Authorization header
        """
        token = self.get_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
    
    @classmethod
    def from_env(cls) -> 'BusinessCentralAuth':
        """Create BusinessCentralAuth instance from environment variables.
        
        Required environment variables:
        - BC_TENANT_ID: Azure AD tenant ID
        - BC_CLIENT_ID: Azure AD application ID
        - BC_CLIENT_SECRET: Azure AD client secret  
        - BC_BASE_URL: Business Central API base URL
        
        Returns:
            BusinessCentralAuth instance
            
        Raises:
            ValueError: If required environment variables are missing
        """
        required_vars = ["BC_TENANT_ID", "BC_CLIENT_ID", "BC_CLIENT_SECRET", "BC_BASE_URL"]
        missing_vars = [var for var in required_vars if not os.getenv(var)]
        
        if missing_vars:
            raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")
        
        return cls(
            tenant_id=os.getenv("BC_TENANT_ID"),
            client_id=os.getenv("BC_CLIENT_ID"),
            client_secret=os.getenv("BC_CLIENT_SECRET"),
            bc_base_url=os.getenv("BC_BASE_URL")
        )