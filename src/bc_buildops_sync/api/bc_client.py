"""Business Central API client for accessing company and account data."""

from typing import Dict, List, Optional, Any
import requests
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from ..auth.bc_auth import BusinessCentralAuth

logger = structlog.get_logger()


class BusinessCentralAPIError(Exception):
    """Base exception for Business Central API errors."""
    pass


class BCCompany:
    """Business Central company representation."""
    
    def __init__(self, data: Dict[str, Any]):
        self.id = data.get("id", "").strip()
        self.name = data.get("name", "").strip()
        self.display_name = data.get("displayName", "").strip()
        self.business_profile_id = data.get("businessProfileId", "").strip()


class BCAccount:
    """Business Central account representation."""
    
    def __init__(self, data: Dict[str, Any]):
        self.id = data.get("id", "").strip()
        self.number = data.get("number", "").strip()
        self.display_name = data.get("displayName", "").strip()
        self.account_category = data.get("accountCategory", "").strip()
        self.blocked = data.get("blocked", False)
        self.account_type = data.get("accountType", "").strip()
        self.account_subcategory = data.get("accountSubcategory", "").strip()


class BusinessCentralClient:
    """Client for interacting with Business Central API."""
    
    def __init__(self, auth: BusinessCentralAuth):
        """Initialize Business Central client.
        
        Args:
            auth: BusinessCentralAuth instance for authentication
        """
        self.auth = auth
        self.session = requests.Session()
        
        logger.info("BusinessCentralClient initialized")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
    )
    def get_companies(self) -> List[BCCompany]:
        """Get all companies from Business Central.
        
        Returns:
            List of BCCompany objects
            
        Raises:
            BusinessCentralAPIError: If API call fails
        """
        logger.info("Fetching companies from Business Central")
        
        url = f"{self.auth.bc_base_url}/companies"
        headers = self.auth.get_auth_headers()
        
        try:
            response = self.session.get(url, headers=headers, timeout=60)
            response.raise_for_status()
            
            data = response.json()
            companies = [BCCompany(company) for company in data.get("value", [])]
            
            logger.info("Successfully fetched companies",
                       company_count=len(companies),
                       companies=[{"id": c.id, "name": c.name, "displayName": c.display_name} 
                                for c in companies])
            
            return companies
            
        except requests.RequestException as e:
            logger.error("Failed to fetch companies from Business Central",
                        error=str(e))
            raise BusinessCentralAPIError(f"Failed to fetch companies: {e}")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
    )
    def get_accounts(self, company_id: str, page_size: int = 1000) -> List[BCAccount]:
        """Get all accounts for a specific company.
        
        Args:
            company_id: Business Central company ID (GUID)
            page_size: Number of records per page (max 1000 for BC)
            
        Returns:
            List of BCAccount objects
            
        Raises:
            BusinessCentralAPIError: If API call fails
        """
        logger.info("Fetching accounts from Business Central",
                   company_id=company_id,
                   page_size=page_size)
        
        all_accounts = []
        skip = 0
        
        while True:
            url = f"{self.auth.bc_base_url}/companies({company_id})/accounts"
            params = {
                "$top": page_size,
                "$skip": skip
            }
            headers = self.auth.get_auth_headers()
            
            try:
                response = self.session.get(url, headers=headers, params=params, timeout=60)
                response.raise_for_status()
                
                data = response.json()
                accounts = data.get("value", [])
                
                if not accounts:
                    break
                
                batch_accounts = [BCAccount(account) for account in accounts]
                all_accounts.extend(batch_accounts)
                
                logger.debug("Fetched account batch",
                           batch_size=len(batch_accounts),
                           total_fetched=len(all_accounts),
                           skip=skip)
                
                # Check if we've reached the end
                if len(accounts) < page_size:
                    break
                
                skip += page_size
                
                # Safety check to prevent infinite loops
                if skip > 50000:  # Reasonable limit
                    logger.warning("Reached maximum skip limit, breaking pagination loop")
                    break
                    
            except requests.RequestException as e:
                logger.error("Failed to fetch accounts from Business Central",
                           company_id=company_id,
                           skip=skip,
                           error=str(e))
                raise BusinessCentralAPIError(f"Failed to fetch accounts: {e}")
        
        logger.info("Successfully fetched all accounts",
                   company_id=company_id,
                   account_count=len(all_accounts))
        
        return all_accounts
    
    def find_company_by_name(self, company_name: str) -> Optional[BCCompany]:
        """Find a company by name (case-insensitive matching).
        
        Args:
            company_name: Company name to search for
            
        Returns:
            BCCompany if found, None otherwise
            
        Raises:
            BusinessCentralAPIError: If API call fails or multiple matches found
        """
        logger.info("Finding company by name", company_name=company_name)
        
        companies = self.get_companies()
        company_name_lower = company_name.lower().strip()
        
        # First try exact matches (case-insensitive)
        exact_matches = []
        for company in companies:
            if (company.name.lower().strip() == company_name_lower or 
                company.display_name.lower().strip() == company_name_lower):
                exact_matches.append(company)
        
        if len(exact_matches) == 1:
            logger.info("Found exact company match",
                       matched_company=exact_matches[0].name,
                       company_id=exact_matches[0].id)
            return exact_matches[0]
        elif len(exact_matches) > 1:
            logger.error("Multiple exact company matches found",
                        company_name=company_name,
                        matches=[{"name": c.name, "displayName": c.display_name, "id": c.id} 
                               for c in exact_matches])
            raise BusinessCentralAPIError(f"Multiple companies match '{company_name}': {[c.name for c in exact_matches]}")
        
        # Try partial matches (contains)
        partial_matches = []
        for company in companies:
            if (company_name_lower in company.name.lower() or
                company_name_lower in company.display_name.lower() or
                company.name.lower() in company_name_lower or
                company.display_name.lower() in company_name_lower):
                partial_matches.append(company)
        
        if len(partial_matches) == 1:
            logger.info("Found partial company match",
                       searched_name=company_name,
                       matched_company=partial_matches[0].name,
                       company_id=partial_matches[0].id)
            return partial_matches[0]
        elif len(partial_matches) > 1:
            logger.error("Multiple partial company matches found",
                        company_name=company_name,
                        matches=[{"name": c.name, "displayName": c.display_name, "id": c.id} 
                               for c in partial_matches])
            raise BusinessCentralAPIError(f"Multiple companies partially match '{company_name}': {[c.name for c in partial_matches]}")
        
        logger.warning("No company found matching name",
                      company_name=company_name,
                      available_companies=[{"name": c.name, "displayName": c.display_name} 
                                         for c in companies])
        return None