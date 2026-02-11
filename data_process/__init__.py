from types import NoneType
from data_validator import *
from datetime import datetime, timedelta

def getDailyTotalIncome(data:dict,day:int):
    try:
        cat_data:dict = data['日收入音浪']
    except KeyError:
        raise ValueError('找不到日度数据')
    else:
        idx = day - 1
        result = []
        for data in cat_data.values():
            try:
                result.append(data[idx])
            except IndexError:
                result.append(0)
    sum = 0
    for i in result:
        if isinstance(i, (int,float)):
            sum += i
    return sum

def getDailySummary(data:dict,cat:str,day:int) -> int | float:
    """
    获取最新月份特定日期的除日收入外项目的收入
    
    :param data: 说明
    :type data: dict
    :param cat: 说明
    :type cat: str
    :param day: 说明
    :type day: int
    :return: 说明
    :rtype: int | float
    """
    try:
        cat_data:dict = data[cat]
    except KeyError:
        raise ValueError('找不到日度数据')
    else:
        idx = day - 1
        result = []
        for data in cat_data.values():
            try:
                result.append(data[idx])
            except IndexError:
                result.append(0)
    sum = 0
    for i in result:
        if isinstance(i, (int,float)):
            sum += i
    return sum

def getMontlySummary(data:dict,cat:str,product:str | NoneType = None):
    """
    获取最新月份的总收入
    
    :param data: 输入的数据
    :type data: dict
    :param cat: 类别名称
    :type cat: str
    :param product: 产品名称，如果存在则获取该产品的月份总收入
    :type product: str | NoneType
    """
    try:
        cat_data:dict = data[cat]
    except KeyError:
        raise ValueError('找不到该类别')
    else: 
        sum = 0
        if not product:
            for col in cat_data.values():
                for val in col:
                    if isinstance(val, (int,float)):
                        sum += val
        elif product:
            try:
                col_data = cat_data[product]
            except KeyError:
                raise ValueError('找不到该产品')
            else:
                for val in col_data:
                    if isinstance(val, (int,float)):
                        sum += val
    return sum

def date_conversion(time:datetime, sys_tz:timedelta, db_tz:timedelta) -> datetime:
    return time - (sys_tz + db_tz)