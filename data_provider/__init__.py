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
    
    def getDailySummary(self,cat:MainCatalog,day:int,month:int = 0 ):
        try:
            if not isinstance(cat,MainCatalog):
                raise ValueError
            if month == 0:
                if cat == MainCatalog.TOTAL_INCOME:
                    cat = MainCatalog.DAILY_YINLANG
                return data_process.getDailySummary(self._data,cat.value,day)
            else:
                return self._data[MainCatalog.DAILY_YINLANG.value][f"{month}月"][day - 1] # 其它数据类别没有归档数据，返回总收入数据
        except ValueError as e:
            logging.error(e)
            raise ValueError(e)
        
    def getMontlySummary(self,cat:MainCatalog,day:int,month:int = 0):
        pass