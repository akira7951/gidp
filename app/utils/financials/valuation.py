class ValuationCalculator:
    """估值模型"""
    
    @staticmethod
    def pe_ratio(price: float,eps: float)->float:
        """計算本益比"""
        return price/eps
    
    @staticmethod
    def pb_ratio(price: float,book_value_per_share: float)->float:
        """計算股價淨值比"""
        return price/book_value_per_share
    
    @staticmethod
    def dcf_valuation(cashflows: int,discount_rate: int)->int:
        """簡單 DCF 估值"""
        pass