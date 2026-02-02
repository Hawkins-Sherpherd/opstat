from dataclasses import dataclass
import tomllib
import pandas as pd
import json

@dataclass
class MainCatalog:
    cat_name:str
    start_col:int
    end_col:int

COL_KW:str = 'Unnamed'
EXCLUDED_CATALOG:tuple = ('总收入',)

if __name__ == '__main__':
    with open('config.preprocess.toml','rb') as fp:
        config = tomllib.load(fp)

    source = config['source_path']
    destination = f"{config['data_dest_path']}converted.json"
    work_sheet_name = config['work_sheet_name']

    df = pd.read_excel(source, sheet_name=work_sheet_name)
    
    main_cats = []

    for idx,col in enumerate(df.columns):
        if COL_KW not in col:
            main_cats.append(MainCatalog(col,idx,0))

    # for cat in main_cats:
    #     cat:MainCatalog
    #     if cat.cat_name in EXCLUDED_CATALOG:
    #         main_cats.remove(cat)

    end_col = len(df.columns) - 1

    for cat in reversed(main_cats):
        cat:MainCatalog
        cat.end_col = end_col
        end_col = cat.start_col - 1
    
    data_body = {cat.cat_name: {} for cat in main_cats}
    data_start_col = main_cats[0].start_col
    
    for i in range(data_start_col + 1, len(df.columns)):
        col_select = df.iloc[0:32,i].values
        for cat in main_cats:
            cat:MainCatalog
            key = cat.cat_name
            if i in range(cat.start_col, cat.end_col + 1):
                data_body[key][col_select[0]] = tuple(j for j in col_select[1:] if pd.notna(j))
    
    with open(destination,'w',encoding='UTF-8') as fp:
        json.dump(fp=fp,obj=data_body,ensure_ascii=False,indent=4)