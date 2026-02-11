from flask import Flask, render_template, request, redirect, url_for, make_response, jsonify
from data_provider import DataSource, MainCategory, Secret, Admin
import logging
from datetime import datetime, timedelta
import os
import threading
import tomllib
import hashlib
from decimal import Decimal
import functools
from collections import defaultdict

app = Flask(__name__, template_folder='templates')

# 配置日志
logging.basicConfig(
        filename = 'serve.log',
        level = logging.INFO,
        format = '%(asctime)s - %(levelname)s - %(message)s'
    )
logger = logging.getLogger(__name__)

with open('config.app.toml','rb') as fp:
    app_config = tomllib.load(fp)
    db_param = {
        'host': app_config['db_addr'],
        'port': app_config['db_port'],
        'password': '',  # 密码可从环境变量或安全存储获取
    }
    credential = app_config['credential']

# --- 工具函数 ---

def prepare_for_json(data):
    """
    递归处理数据，将 datetime 键转换为字符串，将 Decimal 转换为 float，
    以确保能通过 Flask 的 tojson 过滤器序列化。
    """
    if isinstance(data, dict):
        return {
            (k.strftime('%Y-%m-%d') if isinstance(k, datetime) else str(k)): prepare_for_json(v) 
            for k, v in data.items()
        }
    elif isinstance(data, (list, tuple)):
        return [prepare_for_json(i) for i in data]
    elif isinstance(data, (datetime,)):
        return data.strftime('%Y-%m-%d')
    elif isinstance(data, Decimal):
        return float(data)
    return data

# --- 鉴权相关 ---

def check_user_cookie(request):
    user_cookie = request.cookies.get('user_auth')
    if not user_cookie:
        return False
    try:
        username, expire_ts = user_cookie.split('|')
        expire_ts = float(expire_ts)
        if datetime.now().timestamp() > expire_ts:
            return False
        return True
    except Exception:
        return False

def require_user_auth(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not check_user_cookie(request):
            return redirect(url_for('user_login'))
        return func(*args, **kwargs)
    return wrapper

@app.route('/login', methods=['GET', 'POST'])
def user_login():
    error = None
    success = None
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        secret_db_param = {**db_param, **{'password':credential['authenticator_pass']}}
        secret = Secret(secret_db_param)
        if secret.verifyUser(username, password_hash, type='viewer'):
            expire_ts = (datetime.now() + timedelta(minutes=30)).timestamp()
            resp = make_response(redirect(url_for('index')))
            resp.set_cookie('user_auth', f'{username}|{expire_ts}', max_age=1800, httponly=True)
            return resp
        else:
            error = '用户名或密码错误'
    return render_template('user_login.html', error=error, success=success)

@app.route('/logout')
def logout():
    # 检查referer，判断是从管理界面还是用户界面退出
    referer = request.headers.get('Referer', '')
    
    # 如果referer包含/admin，则跳转到管理登录页面
    if '/admin' in referer:
        redirect_url = url_for('admin_login')
    else:
        redirect_url = url_for('user_login')
    
    resp = make_response(redirect(redirect_url))
    resp.delete_cookie('user_auth')
    resp.delete_cookie('admin_auth')
    return resp

def check_auth_cookie(request):
    auth_cookie = request.cookies.get('admin_auth')
    if not auth_cookie:
        logger.debug("No admin_auth cookie")
        return False

    try:
        username, expire_ts = auth_cookie.split('|')
        expire_ts = float(expire_ts)
    except Exception as e:
        logger.warning(f"Malformed admin_auth cookie: {auth_cookie}, error: {e}")
        return False

    # 1. 检查过期时间
    if datetime.now().timestamp() > expire_ts:
        logger.info(f"Admin cookie expired: {username}, expire_ts={expire_ts}")
        return False

    # 2. 数据库验证管理员身份
    try:
        secret_db_param = {**db_param, **{'password': credential['authenticator_pass']}}
        secret = Secret(secret_db_param)
        admin = get_admin()                     # 此处使用 admin_pass
    except Exception as e:
        logger.error(f"Failed to initialize admin/secret: {e}")
        return False

    try:
        # 查询该用户是否在管理员表中
        admin_list = admin.queryAdmin(username)   # 可能返回空列表，或抛出异常
        logger.debug(f"queryAdmin({username}) returned: {admin_list}")
    except Exception as e:
        logger.error(f"Error querying admin '{username}': {e}")
        return False

    if not admin_list:
        logger.warning(f"Admin user not found in database: {username}")
        return False

    logger.info(f"Admin auth success: {username}")
    return True

def require_admin_auth(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not check_auth_cookie(request):
            resp = redirect(url_for('admin_login'))
            resp.delete_cookie('admin_auth')
            return resp
        return func(*args, **kwargs)
    return wrapper

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    error = None
    success = None
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        secret_db_param = {**db_param, **{'password':credential['authenticator_pass']}}
        secret = Secret(secret_db_param)
        
        # 使用数据库验证管理员身份，不再硬编码用户名
        if secret.verifyUser(username, password_hash, type='admin'):
            expire_ts = (datetime.now() + timedelta(minutes=30)).timestamp()
            resp = make_response(redirect(url_for('admin_page')))
            resp.set_cookie('admin_auth', f'{username}|{expire_ts}', max_age=1800, httponly=True)
            return resp
        else:
            error = '用户名或密码错误'
    return render_template('admin_login.html', error=error, success=success)

@app.route('/admin')
@require_admin_auth
def admin_page():
    auth_cookie = request.cookies.get('admin_auth')
    username = ''
    expire_ts = 0
    if auth_cookie:
        try:
            username, expire_ts_str = auth_cookie.split('|')
            expire_ts = float(expire_ts_str)   # 过期时间戳（秒）
        except Exception:
            pass
    return render_template('admin.html', username=username, expire_ts=expire_ts)

# --- 数据源获取 ---

def get_data_source():
    return DataSource({**db_param, **{'password':credential['viewer_pass']}})

def get_admin():
    return Admin({**db_param, **{'password':credential['admin_pass']}})

# --- 主页面 ---

@app.route('/')
@require_user_auth
def index():
    """主仪表板页面"""
    data_source = get_data_source()
    if not data_source:
        return "Error loading data", 500
    
    current_month = data_source.getMostRecentMonth()
    
    # 基础指标
    context = {
        'title': f'{current_month.month}月直播运营数据',
        'total_income': f"{data_source.getMontlySummary(MainCategory.TOTAL_INCOME, current_month):,}",
        'daily_yinlang': f"{data_source.getTotalYinLang():,}",
        'daily_yinlang_label': '日收入音浪',
        'non_unique': f"{data_source.getNonUnique():,}",
        'non_unique_label': '回流',
        'taxed_income': f"{data_source.getTaxedTotalIncome():,}",
        'taxed_income_label': '总收入',
        'real_income': f"{data_source.getRealIncome():,}",
        'real_income_label': '实际收入',
        'current_month': current_month,
        'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    # 1. 处理总收入趋势 (保留你原有的逻辑，但确保返回的是 JSON 友好的格式)
    total_income_trend_raw = data_source.getTotalIncomeTrend()
    month_series = defaultdict(list)
    for k, v in total_income_trend_raw.items():
        if isinstance(k, datetime):
            m = k.strftime('%Y-%m')
            val = float(v) if isinstance(v, Decimal) else v
            month_series[m].append({'date': k.strftime('%Y-%m-%d'), 'value': val})
        elif isinstance(k, tuple):
            for idx, date in enumerate(k):
                m = date.strftime('%Y-%m') if isinstance(date, datetime) else str(date)
                val = v[idx] if isinstance(v, (list, tuple)) else v
                val = float(val) if isinstance(val, Decimal) else val
                month_series[m].append({'date': date.strftime('%Y-%m-%d'), 'value': val})
        else:
            val = float(v) if isinstance(v, Decimal) else v
            month_series[str(k)].append({'date': str(k), 'value': val})

    chart_trend = {}
    for m in month_series:
        sorted_items = sorted(month_series[m], key=lambda x: x['date'])
        chart_trend[m] = [item['value'] for item in sorted_items]

    # 2. 获取并处理其他趋势数据 (使用 prepare_for_json 解决 datetime key 报错)
    product_income_trend = prepare_for_json(data_source.getProductIncomeTrend(MainCategory.DAILY_YINLANG, current_month))
    non_unique_trend = prepare_for_json(data_source.getNonUniqueTrend())
    hongbao_trend = prepare_for_json(data_source.getHongBaoTrend())
    
    product_summary = data_source.getProductSummaryForCategory(MainCategory.DAILY_YINLANG, current_month)
    product_ratio = data_source.getProductIncomeRatioForCategory(MainCategory.DAILY_YINLANG)

    context.update({
        'total_income_trend': chart_trend,
        'product_income_trend': product_income_trend,
        'non_unique_trend': non_unique_trend,
        'hongbao_trend': hongbao_trend,
        'product_summary': product_summary,
        'product_ratio': product_ratio,
    })
    
    print(context)
    return render_template('dashboard.html', **context)

# ==================== API 路由 ====================

@app.route('/api/products')
@require_admin_auth
def api_get_products():
    try:
        data_source = get_data_source()
        if not data_source:
            return jsonify({'success': False, 'message': 'Failed to load data'}), 500
        products = data_source.getProduct()
        return jsonify({'success': True, 'products': list(products)})
    except Exception as e:
        logger.error(f"Failed to get products: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/data/<category>')
@require_admin_auth
def api_get_data(category):
    try:
        data_source = get_data_source()
        category_map = {
            'daily_yinlang': MainCategory.DAILY_YINLANG,
            'non_unique': MainCategory.NON_UNIQUE, # 添加此映射
            'hongbao': MainCategory.HONGBAO,
            'vivo': MainCategory.VIVO,
            'bytedance': MainCategory.BYTEDANCE,
            'qq': MainCategory.QQ
        }
        if category not in category_map:
            return jsonify({'success': False, 'message': 'Invalid category'}), 400
        
        admin = get_admin()
        cat_enum = category_map[category]
        income_data = admin.queryIncome(category=cat_enum)
        
        data = [
            {
                'product': record['product'],
                'date': record['date'].strftime('%Y-%m-%d') if hasattr(record['date'], 'strftime') else str(record['date']),
                'income': float(record['income']) if isinstance(record['income'], Decimal) else record['income']
            }
            for record in income_data
        ]
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        logger.error(f"Failed to get data for {category}: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/admin/users')
@require_admin_auth
def api_admin_get_users():
    try:
        user_type = request.args.get('type', 'viewer')
        admin = get_admin()
        raw_users = admin.queryAdmin() if user_type == 'admin' else admin.queryViewer()
        
        # 统一字段名为 username
        users = []
        for user in raw_users:
            username = user.get('admin_name') or user.get('viewer_name')
            users.append({'username': username})
        
        return jsonify({'success': True, 'users': users})
    except Exception as e:
        logger.error(f"Failed to get users: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/admin/verify-password', methods=['POST'])
@require_admin_auth
def api_verify_password():
    try:
        data = request.get_json()
        password = data.get('password', '')
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        auth_cookie = request.cookies.get('admin_auth')
        username, _ = auth_cookie.split('|')
        
        secret_db_param = {**db_param, **{'password': credential['authenticator_pass']}}
        secret = Secret(secret_db_param)
        if secret.verifyUser(username, password_hash, type='admin'):
            return jsonify({'success': True})
        return jsonify({'success': False, 'message': 'Incorrect password'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/admin/archived_income', methods=['GET'])
@require_admin_auth
def api_admin_get_archived_income():
    """获取归档总收入数据"""
    try:
        admin = get_admin()
        data = admin.queryArchivedIncome()
        
        # 转换为JSON友好格式
        result = []
        for item in data:
            result.append({
                'date': item['date'].strftime('%Y-%m-%d') if isinstance(item['date'], datetime) else str(item['date']),
                'income': float(item['income']) if isinstance(item['income'], Decimal) else item['income']
            })
        
        return jsonify({'success': True, 'data': result})
    except Exception as e:
        logger.error(f"Failed to get archived income: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/admin/calculate_daily_income', methods=['POST'])
@require_admin_auth
def api_admin_calculate_daily_income():
    """计算指定日期的总收入音浪"""
    try:
        payload = request.get_json()
        date_str = payload.get('date', '')
        
        if not date_str:
            return jsonify({'success': False, 'message': '日期不能为空'}), 400
        
        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
        data_source = get_data_source()
        
        # 获取该日期的总收入音浪
        total_income = data_source.getDailySummary(MainCategory.DAILY_YINLANG, date_obj)
        
        if total_income is None:
            return jsonify({'success': False, 'message': f'日期 {date_str} 没有收入数据'}), 404
        
        return jsonify({
            'success': True, 
            'income': int(total_income),
            'date': date_str
        })
    except ValueError:
        return jsonify({'success': False, 'message': '日期格式错误，请使用 YYYY-MM-DD 格式'}), 400
    except Exception as e:
        logger.error(f"Failed to calculate daily income: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/admin/submit', methods=['POST'])
@require_admin_auth
def api_admin_submit():
    try:
        payload = request.get_json()
        category_name = payload.get('category', '')
        changes = payload.get('changes', [])
        section = payload.get('section', '')
        admin = get_admin()
        
        category_map = {
            '日收入音浪': MainCategory.DAILY_YINLANG,
            '回流': MainCategory.NON_UNIQUE,
            '红包': MainCategory.HONGBAO,
            'VIVO': MainCategory.VIVO,
            '字节': MainCategory.BYTEDANCE,
            'QQ': MainCategory.QQ
        }
        
        # 归档总收入的特殊section标识
        archived_income_section = 'archived_income'
        
        # 记录处理的操作数
        processed_count = 0
        error_count = 0
        
        for change in changes:
            try:
                op_type = change.get('type')
                
                # 处理数据类别（日收入音浪、回流、红包等）
                if category_name in category_map:
                    cat_enum = category_map[category_name]
                    data = change.get('data', {})
                    
                    if op_type == 'delete':
                        # 删除操作
                        product = data.get('product')
                        date_str = data.get('date')
                        if product and date_str:
                            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
                            admin.deleteIncome(cat_enum, product, date_obj)
                            processed_count += 1
                            logger.info(f"Deleted income: {cat_enum.value}, {product}, {date_str}")
                    
                    elif op_type == 'upsert':
                        # 新增或更新操作
                        product = data.get('product', '').strip()
                        date_str = data.get('date', '').strip()
                        income_str = data.get('income', '0')
                        
                        # 验证必填字段
                        if not product or not date_str:
                            logger.warning(f"Skipping invalid data: product={product}, date={date_str}")
                            error_count += 1
                            continue
                        
                        # 解析日期和收入
                        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
                        try:
                            income = int(income_str) if income_str else 0
                        except ValueError:
                            income = 0
                        
                        # 先删除已存在的记录，再插入新记录（实现 upsert）
                        admin.deleteIncome(cat_enum, product, date_obj)
                        admin.addIncome(cat_enum, product, date_obj, income)
                        processed_count += 1
                        logger.info(f"Upserted income: {cat_enum.value}, {product}, {date_str}, {income}")
                
                # 处理归档总收入
                elif section == archived_income_section:
                    data = change.get('data', {})
                    
                    if op_type == 'delete':
                        # 删除归档总收入记录
                        date_str = data.get('date')
                        if date_str:
                            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
                            admin.deleteArchivedIncome(date_obj)
                            processed_count += 1
                            logger.info(f"Deleted archived income: {date_str}")
                    
                    elif op_type == 'upsert':
                        # 新增或更新归档总收入
                        date_str = data.get('date', '').strip()
                        income_str = data.get('income', '0')
                        
                        # 验证必填字段
                        if not date_str:
                            logger.warning(f"Skipping invalid archived income: date={date_str}")
                            error_count += 1
                            continue
                        
                        # 解析日期和收入
                        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
                        try:
                            income = int(income_str) if income_str else 0
                        except ValueError:
                            income = 0
                        
                        # 先删除已存在的记录，再插入新记录（实现 upsert）
                        admin.deleteArchivedIncome(date_obj)
                        admin.addArchivedIncome(date_obj, income)
                        processed_count += 1
                        logger.info(f"Upserted archived income: {date_str}, {income}")
                
                # 处理产品管理
                elif section == 'product_manage':
                    data = change.get('data', {})
                    
                    if op_type == 'delete':
                        # 删除产品
                        product_name = data.get('name', '').strip()
                        if product_name:
                            admin.deleteProduct(product_name)
                            processed_count += 1
                            logger.info(f"Deleted product: {product_name}")
                    
                    elif op_type == 'upsert':
                        # 新增产品
                        product_name = data.get('name', '').strip()
                        if product_name:
                            try:
                                admin.addProduct(product_name)
                                processed_count += 1
                                logger.info(f"Added product: {product_name}")
                            except Exception as e:
                                # 产品可能已存在，忽略错误
                                logger.warning(f"Product may already exist: {product_name}, {e}")
                                processed_count += 1
                
                # 处理用户管理
                elif section in ['user_manage', 'admin_manage']:
                    user_type = 'admin' if section == 'admin_manage' else 'viewer'
                    
                    if op_type == 'delete':
                        # 删除用户
                        username = change.get('username', '').strip()
                        if username:
                            if user_type == 'admin':
                                admin.deleteAdmin(username)
                            else:
                                admin.deleteViewer(username)
                            processed_count += 1
                            logger.info(f"Deleted {user_type}: {username}")
                    
                    elif op_type == 'upsert':
                        # 新增或更新用户
                        data = change.get('data', {})
                        username = data.get('username', '').strip()
                        password = data.get('password', '')
                        password_changed = data.get('passwordChanged', False)
                        
                        if not username:
                            logger.warning("Skipping user with empty username")
                            error_count += 1
                            continue
                        
                        # 处理密码
                        if password_changed and password:
                            pwd_hash = hashlib.sha256(password.encode()).hexdigest()
                        else:
                            pwd_hash = None
                        
                        # 尝试添加或更新
                        if user_type == 'admin':
                            try:
                                # 尝试添加新用户
                                if pwd_hash:
                                    admin.addAdmin(username, pwd_hash)
                                else:
                                    # 没有密码，使用默认密码
                                    default_pwd = hashlib.sha256('default123'.encode()).hexdigest()
                                    admin.addAdmin(username, default_pwd)
                                processed_count += 1
                                logger.info(f"Added admin: {username}")
                            except Exception as add_error:
                                # 用户已存在，尝试更新
                                if pwd_hash:
                                    admin.updateAdmin(username, password=pwd_hash)
                                    processed_count += 1
                                    logger.info(f"Updated admin: {username}")
                                else:
                                    logger.warning(f"Admin exists but no password to update: {username}")
                                    error_count += 1
                        else:
                            try:
                                # 尝试添加新用户
                                if pwd_hash:
                                    admin.addViewer(username, pwd_hash)
                                else:
                                    # 没有密码，使用默认密码
                                    default_pwd = hashlib.sha256('default123'.encode()).hexdigest()
                                    admin.addViewer(username, default_pwd)
                                processed_count += 1
                                logger.info(f"Added viewer: {username}")
                            except Exception as add_error:
                                # 用户已存在，尝试更新
                                if pwd_hash:
                                    admin.updateViewer(username, password=pwd_hash)
                                    processed_count += 1
                                    logger.info(f"Updated viewer: {username}")
                                else:
                                    logger.warning(f"Viewer exists but no password to update: {username}")
                                    error_count += 1
            
            except Exception as change_error:
                error_count += 1
                logger.error(f"Error processing change: {change_error}, change: {change}")
                continue
        
        # 返回结果
        if error_count > 0:
            message = f'处理完成: {processed_count} 个成功, {error_count} 个失败'
        else:
            message = f'变更已应用: {processed_count} 个操作成功'
        
        return jsonify({
            'success': True, 
            'message': message,
            'processed': processed_count,
            'errors': error_count
        })
        
    except Exception as e:
        logger.error(f"Submit failed: {e}")
        return jsonify({'success': False, 'message': f'提交失败: {str(e)}'}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)