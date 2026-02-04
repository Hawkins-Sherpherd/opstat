import data_process
import json
import re
import logging
from enum import Enum

class MainCatalog(Enum):
    """
    MainCatalog：主要数据类别

    TOTAL_INCOME：总收入
    DAILTY_YINLANG：日收入音浪
    NON_UNIQUE：回流
    HONGBAO：红包
    VIVO：VIVO
    BYTEDANCE：字节
    QQ：QQ
    """
    TOTAL_INCOME = "总收入"
    DAILY_YINLANG = "日收入音浪"
    NON_UNIQUE = "回流"
    HONGBAO = "红包"
    VIVO = "VIVO"
    BYTEDANCE = "字节"
    QQ = "QQ"

class DataSource:
    def _load_json(self,path:str) -> dict:
        with open(path,'r',encoding='UTF-8') as fp:
            return json.load(fp)
        
    def __init__(self,path:str,type:str='json'):
        try:
            if type == 'json':
                self._data:dict = self._load_json(path)
            total_income:dict = self._data['总收入']
            self._MAX_ARC_MONTH = sorted(int(re.findall(r'\d+',m)[0]) for m in total_income.keys())[-1]
        except Exception as e:
            logging.error(e)
            raise e
    
    def getDailySummary(self,cat:MainCatalog,day:int,month:int = 0) -> int | float:
        """
        获取特定类别的每日汇总数据
        
        :param self: Description
        :param cat: Description
        :type cat: MainCatalog
        :param day: Description
        :type day: int
        :param month: Description
        :type month: int
        """
        try:
            if not isinstance(cat,MainCatalog):
                raise ValueError
            if month == 0 or month == self._MAX_ARC_MONTH + 1:
                if cat == MainCatalog.TOTAL_INCOME:
                    cat = MainCatalog.DAILY_YINLANG
                return data_process.getDailySummary(self._data,cat.value,day)
            else:
                return self._data[MainCatalog.TOTAL_INCOME.value][f"{month}月"][day - 1] # 其它数据类别没有归档数据，返回总收入数据
        except ValueError as e:
            logging.error(e)
            raise ValueError(e)
        
    def getMontlySummary(self,cat:MainCatalog,month:int = 0) -> int | float:
        """
        获取特定类别的每月汇总数据
        
        :param self: Description
        :param cat: Description
        :type cat: MainCatalog
        :param month: Description
        :type month: int
        :return: Description
        :rtype: int | float
        """
        try:
            if not isinstance(cat,MainCatalog):
                raise ValueError
            if month == 0 or month == self._MAX_ARC_MONTH + 1:
                if cat == MainCatalog.TOTAL_INCOME:
                    cat = MainCatalog.DAILY_YINLANG
                return data_process.getMontlySummary(self._data,cat.value)
            else:
                return sum(self._data[MainCatalog.TOTAL_INCOME.value][f"{month}月"]) # 其它数据类别没有归档数据，返回总收入数据
        except ValueError as e:
            logging.error(e)
            raise ValueError(e)
        
    def getCurrentMonth(self) -> int:
        """
        获取当前数据对应的最新月份
        
        :return: 说明
        :rtype: int
        """
        return 12 if self._MAX_ARC_MONTH == 12 else self._MAX_ARC_MONTH + 1

    def getTotalYinLang(self) -> int:
        return int(self.getMontlySummary(MainCatalog.DAILY_YINLANG))
    
    def getNonUnique(self) -> int:
        hong_bao = self.getMontlySummary(MainCatalog.HONGBAO)
        return int(self.getMontlySummary(MainCatalog.NON_UNIQUE) + hong_bao)
    
    def getTaxedTotalIncome(self) -> int:
        return int(self.getMontlySummary(MainCatalog.TOTAL_INCOME) / 10 * 0.42)
    
    def getRealIncome(self) -> int:
        return self.getTaxedTotalIncome() - (self.getNonUnique() // 10)
    
    def getTotalIncomeTrend(self) -> dict | list:
        if self._MAX_ARC_MONTH == 12:
            return self._data[MainCatalog.TOTAL_INCOME.value]
        else:
            try:
                trend = {f"{self._MAX_ARC_MONTH + 1}月":[]}
                total_income:list = trend[f"{self._MAX_ARC_MONTH + 1}月"]
                for day in range(1,32):
                    total_income.append(self.getDailySummary(MainCatalog.TOTAL_INCOME,day))
                return {**trend, **self._data[MainCatalog.TOTAL_INCOME.value]}
            except Exception as e:
                logging.error(e)
                raise e

    def getProductIncomeTrend(self) -> dict:
        return self._data[MainCatalog.DAILY_YINLANG.value]
    
    def getNonUniqueTrend(self) -> dict:
        return self._data[MainCatalog.NON_UNIQUE.value]
    
    def getHongBaoTrend(self) -> dict:
        return self._data[MainCatalog.HONGBAO.value]
    
    def getProduct(self) -> dict:
        return {cat:[*self._data[cat].keys()] for cat in self._data.keys() if cat != '总收入'}
    
    def getProductSummary(self,cat:MainCatalog,product:str) -> int:
        try:
            return sum(self._data[cat.value][product])
        except KeyError as e:
            logging.error(e)
            raise e
        
    def getProductSummaryForCatalog(self,cat:MainCatalog) -> dict:
        product:list = self.getProduct()[cat.value]
        return {prd:self.getProductSummary(cat,prd) for prd in product}
    
    def getProductIncomeRatioForCatalog(self,cat:MainCatalog) -> dict:
        product_summary = self.getProductSummaryForCatalog(cat)
        total = sum(product_summary.values())
        return {prd:round(product_summary[prd] / total * 100,2) for prd in product_summary.keys()}