"""Account mapping logic between Business Central and BuildOps."""

import hashlib
from typing import Dict, Any, Optional
import structlog
from ..api.bc_client import BCAccount

logger = structlog.get_logger()


class AccountMapper:
    """Maps Business Central accounts to BuildOps GL account format."""
    
    # Mapping from BC accountCategory to BuildOps accountType
    ACCOUNT_TYPE_MAPPING = {
        "Assets": "asset",
        "Liabilities": "liability", 
        "Equity": "equity",
        "Income": "income",
        "Cost of Goods Sold": "expense",
        "Expense": "expense",
        # Additional mappings for various BC categories
        "Current Assets": "asset",
        "Fixed Assets": "asset", 
        "Current Liabilities": "liability",
        "Long Term Liabilities": "liability",
        "Revenue": "income",
        "Operating Expenses": "expense",
        "Other Income": "income",
        "Other Expenses": "expense"
    }
    
    def __init__(self):
        """Initialize account mapper."""
        logger.info("AccountMapper initialized")
    
    def map_bc_account_to_buildops(self, bc_account: BCAccount) -> Dict[str, Any]:
        """Map a Business Central account to BuildOps GL account format.
        
        Args:
            bc_account: Business Central account object
            
        Returns:
            Dictionary with BuildOps GL account data
        """
        logger.debug("Mapping BC account to BuildOps format",
                    bc_account_id=bc_account.id,
                    bc_account_number=bc_account.number,
                    bc_category=bc_account.account_category)
        
        # Map account category to BuildOps account type
        account_type = self._map_account_category(bc_account.account_category)
        
        # BuildOps GL account structure
        buildops_account = {
            "name": self._normalize_text(bc_account.display_name),
            "accountNumber": self._normalize_text(bc_account.number),
            "accountType": account_type,
            "isActive": not bc_account.blocked,  # Inverse logic
            "accountingRefId": bc_account.id,  # Use BC GUID as reference
            "accountingApplication": "dynamics365bc"
        }
        
        logger.debug("Successfully mapped BC account to BuildOps format",
                    bc_account_id=bc_account.id,
                    buildops_data=buildops_account)
        
        return buildops_account
    
    def _map_account_category(self, bc_category: str) -> str:
        """Map BC account category to BuildOps account type.
        
        Args:
            bc_category: Business Central account category
            
        Returns:
            BuildOps account type
        """
        normalized_category = bc_category.strip()
        
        # Direct mapping lookup
        if normalized_category in self.ACCOUNT_TYPE_MAPPING:
            return self.ACCOUNT_TYPE_MAPPING[normalized_category]
        
        # Fallback logic based on keywords
        category_lower = normalized_category.lower()
        
        if any(keyword in category_lower for keyword in ["asset", "receivable", "inventory", "cash", "bank"]):
            return "asset"
        elif any(keyword in category_lower for keyword in ["liability", "payable", "loan", "debt"]):
            return "liability"
        elif any(keyword in category_lower for keyword in ["equity", "capital", "retained"]):
            return "equity"
        elif any(keyword in category_lower for keyword in ["income", "revenue", "sale"]):
            return "income"
        elif any(keyword in category_lower for keyword in ["expense", "cost", "operating"]):
            return "expense"
        
        logger.warning("Unknown account category, defaulting to expense",
                      bc_category=bc_category)
        return "expense"  # Default fallback
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text by stripping whitespace and handling None values.
        
        Args:
            text: Input text
            
        Returns:
            Normalized text
        """
        if not text:
            return ""
        return text.strip()
    
    def calculate_account_hash(self, buildops_account: Dict[str, Any]) -> str:
        """Calculate hash for BuildOps account data to detect changes.
        
        Args:
            buildops_account: BuildOps GL account data
            
        Returns:
            SHA-256 hash string
        """
        # Create a consistent string representation for hashing
        hash_data = {
            "name": buildops_account.get("name", ""),
            "accountNumber": buildops_account.get("accountNumber", ""),
            "accountType": buildops_account.get("accountType", ""),
            "isActive": buildops_account.get("isActive", True)
        }
        
        # Sort keys to ensure consistent hash
        hash_string = str(sorted(hash_data.items()))
        
        return hashlib.sha256(hash_string.encode('utf-8')).hexdigest()[:16]