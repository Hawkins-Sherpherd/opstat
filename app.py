from flask import Flask, render_template, jsonify
from data_provider import DataSource, MainCatalog
import logging
from datetime import datetime
import os
import threading

app = Flask(__name__, template_folder='templates')

# 配置日志
logging.basicConfig(
        filename = 'serve.log',
        level = logging.INFO,
        format = '%(asctime)s - %(levelname)s - %(message)s'
    )
logger = logging.getLogger(__name__)

# DataSource 缓存与锁，用于基于文件 mtime 的按需重载
_DATA_SOURCE_LOCK = threading.Lock()
_DATA_SOURCE_CACHE = {
    'ds': None,
    'mtime': None,
    'path': 'converted.json'
}


def get_data_source():
    """返回缓存的 DataSource，若源文件 mtime 发生变化则重建。"""
    path = _DATA_SOURCE_CACHE['path']
    try:
        mtime = os.path.getmtime(path)
    except OSError as e:
        logger.error(f"Data source file error: {e}")
        return None

    with _DATA_SOURCE_LOCK:
        # 若未初始化或文件已更新，则重新创建 DataSource
        if _DATA_SOURCE_CACHE['ds'] is None or _DATA_SOURCE_CACHE['mtime'] != mtime:
            try:
                _DATA_SOURCE_CACHE['ds'] = DataSource(path, type='json')
                _DATA_SOURCE_CACHE['mtime'] = mtime
                logger.info(f"Loaded DataSource from {path} (mtime={mtime})")
            except Exception as e:
                logger.error(f"Failed to (re)initialize DataSource: {e}")
                _DATA_SOURCE_CACHE['ds'] = None
                _DATA_SOURCE_CACHE['mtime'] = None
        return _DATA_SOURCE_CACHE['ds']

@app.route('/')
def index():
    """主仪表板页面"""
    data_source = get_data_source()
    
    if not data_source:
        return "Error loading data", 500
    
    try:
        # 获取关键指标
        context = {
            'title': f'{data_source.getCurrentMonth()}月直播运营数据',
            'total_income': f"{data_source.getMontlySummary(MainCatalog.TOTAL_INCOME):,}",
            'daily_yinlang': f"{data_source.getTotalYinLang():,}",
            'daily_yinlang_label': '日收入音浪',
            'non_unique': f"{data_source.getNonUnique():,}",
            'non_unique_label': '回流',
            'taxed_income': f"{data_source.getTaxedTotalIncome():,}",
            'taxed_income_label': '总收入',
            'real_income': f"{data_source.getRealIncome():,}",
            'real_income_label': '实际收入',
            'current_month': data_source.getCurrentMonth(),
            'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        # 获取趋势数据
        total_income_trend = data_source.getTotalIncomeTrend()
        product_income_trend = data_source.getProductIncomeTrend()
        non_unique_trend = data_source.getNonUniqueTrend()
        hongbao_trend = data_source.getHongBaoTrend()
        
        # 获取产品统计
        product_summary = data_source.getProductSummaryForCatalog(MainCatalog.DAILY_YINLANG)
        product_ratio = data_source.getProductIncomeRatioForCatalog(MainCatalog.DAILY_YINLANG)
        
        context.update({
            'total_income_trend': total_income_trend,
            'product_income_trend': product_income_trend,
            'non_unique_trend': non_unique_trend,
            'hongbao_trend': hongbao_trend,
            'product_summary': product_summary,
            'product_ratio': product_ratio,
        })
        
        return render_template('dashboard.html', **context)
    
    except Exception as e:
        logger.error(f"Error rendering dashboard: {e}")
        return f"Error: {str(e)}", 500

# @app.route('/api/data')
# def api_data():
#     """API端点提供JSON数据"""
#     data_source = init_data_source()
    
#     if not data_source:
#         return jsonify({'error': 'Failed to load data'}), 500
    
#     try:
#         response = {
#             'total_income': data_source.getMontlySummary(MainCatalog.TOTAL_INCOME),
#             'daily_yinlang': data_source.getTotalYinLang(),
#             'non_unique': data_source.getNonUnique(),
#             'taxed_income': data_source.getTaxedTotalIncome(),
#             'real_income': data_source.getRealIncome(),
#             'current_month': data_source.getCurrentMonth(),
#             'total_income_trend': data_source.getTotalIncomeTrend(),
#             'product_income_trend': data_source.getProductIncomeTrend(),
#             'non_unique_trend': data_source.getNonUniqueTrend(),
#             'hongbao_trend': data_source.getHongBaoTrend(),
#         }
#         return jsonify(response)
    
#     except Exception as e:
#         logger.error(f"API Error: {e}")
#         return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
