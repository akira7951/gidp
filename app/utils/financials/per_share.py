class PerShareCalculator:
    """每股指標計算"""
    
    @staticmethod
    def earnings_per_share(net_income: int,shares_outstanding: int)->float:
        """計算每股盈餘 EPS"""
        return net_income/shares_outstanding
    
    @staticmethod
    def book_value_per_share(total_equity: int,shares_outstanding: int)->float:
        """計算每股淨值"""
        return total_equity/shares_outstanding
    
    @staticmethod
    def cash_flow_per_share(cashflow: int,shares_outstanding: int)->float:
        """計算每股現金流"""
        return cashflow/shares_outstanding
