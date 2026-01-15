class MarginFinancingCalculator:
    """融資融券相關計算"""
    
    @staticmethod
    def margin_balance(total_financing,total_securities):
        """計算融資餘額比率"""
        return total_financing/total_securities

    @staticmethod
    def short_selling_balance(total_short,total_securities):
        """計算融券餘額比率"""
        return total_short/total_securities

    @staticmethod
    def financing_turnover(trade_volume,total_financing):
        """計算融資周轉率"""
        return trade_volume/total_financing
