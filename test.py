from data_process import *
import data_provider
import json

if __name__ == '__main__':
    with open('converted.json','r',encoding='UTF-8') as fp:
        data = json.load(fp)
    print(getDailySummary(data,'日收入音浪',3))
    data_class = data_provider.DataSource('converted.json')
    print(data_class.getDailySummary(data_provider.MainCatalog.DAILY_YINLANG,8))

    