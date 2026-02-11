import data_process
import json
import re
import logging
import pymysql
from enum import Enum
from warnings import deprecated
from datetime import timedelta, datetime, timezone
from decimal import Decimal
from typing import Optional, Any, Dict, List, Tuple
import gc

class MainCategory(Enum):
    """
    MainCategory：主要数据类别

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

def exception_handler(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logging.error(e)
            raise
    return wrapper

class DataSource:
    _DataSource__db: pymysql.Connection
    _DataSource__tz: timedelta
    _DataSource__db__tz: timedelta
    type: str
    
    @exception_handler
    def __load_mysql(self, param: Dict[str, Any]) -> None:
        full_param: Dict[str, Any] = {**param, **{'user':'opstat-viewer','db':'opstat'}}
        self.__db = pymysql.Connection(**full_param)
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        cur.execute('SELECT TIMEDIFF(NOW(), UTC_TIMESTAMP);')
        res: Optional[Tuple[Any, ...]] = cur.fetchone()
        if res:
            self.__db__tz: timedelta = res[0]
        tz: Optional[timedelta] = datetime.now().astimezone().utcoffset()
        if isinstance(tz, timedelta):
            self.__tz: timedelta = tz
        else:
            self.__tz: timedelta = timedelta(0)
        
    @exception_handler
    def __init__(self, path: str | Dict[str, Any], type: str = 'mysql') -> None:
        self.type = type
        if self.type == 'mysql':
            if not isinstance(path, dict):
                raise TypeError('path must be a dict when using MySQL data source!')
            else:
                self.__load_mysql(path)
    
    def getDailySummary(self, cat: MainCategory, date: datetime) -> Optional[int]:
        return self.__getDailySummaryMySQL(cat, date)

    @exception_handler
    def __getDailySummaryMySQL(self, cat: MainCategory, date: datetime) -> Optional[int]:
        if cat == MainCategory.TOTAL_INCOME:
            cat = MainCategory.DAILY_YINLANG
        sql: str = "SELECT income FROM income WHERE category = %s AND date = %s;"
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        cur.execute(sql, (cat.value, date))
        res: tuple = cur.fetchall()
        if res:
            res_tuple: Tuple[Any, ...] = tuple(i[0] for i in res)
        else:
            return None
        return sum(res_tuple)
        
    def getMontlySummary(self, cat: MainCategory, month: datetime) -> int:
        return self.__getMontlySummaryMySQL(cat, month)
        
    @exception_handler
    def __getMontlySummaryMySQL(self, cat: MainCategory, month: datetime) -> int:
        def __query(cat: MainCategory, cur: pymysql.cursors.Cursor) -> int:
            cat = MainCategory.DAILY_YINLANG if cat == MainCategory.TOTAL_INCOME else cat
            sql: str = "SELECT income FROM income WHERE category = %s AND date >= %s AND date < %s;"
            cur.execute(sql, (cat.value, first_day, last_day))
            res: tuple = cur.fetchall()
            if res:
                res_tuple: Tuple[Any, ...] = tuple(i[0] for i in res)
                return sum(res_tuple)
            else:
                return 0
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        first_day: datetime = datetime(month.year, month.month, 1)
        if month.month == 12:
            last_day: datetime = datetime(month.year + 1, 1, 1)
        else:
            last_day: datetime = datetime(month.year, month.month + 1, 1)
        if cat == MainCategory.TOTAL_INCOME:
            sql: str = "SELECT income FROM archived_total_income WHERE date >= %s AND date < %s;"
            cur.execute(sql, (first_day, last_day))
            res: tuple = cur.fetchall()
            if res:
                res_tuple: Tuple[Any, ...] = tuple(i[0] for i in res)
                return sum(res_tuple)
            else:
                return __query(cat, cur)
        else:
            return __query(cat, cur)
    
    @exception_handler
    def getMostRecentMonth(self) -> datetime:
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        sql: str = "SELECT date FROM income WHERE 1=1 LIMIT 1;"
        cur.execute(sql)
        res: Optional[Tuple[datetime, ...]] = cur.fetchone()
        if res:
            date_val: datetime = res[0]
            return date_val
        else:
            return datetime(1970, 1, 1)

    def getTotalYinLang(self) -> int:
        result: int | float = self.getMontlySummary(MainCategory.DAILY_YINLANG, self.getMostRecentMonth())
        return int(result)
    
    def getNonUnique(self) -> int:
        hong_bao: int | float = self.getMontlySummary(MainCategory.HONGBAO, self.getMostRecentMonth())
        non_unique: int | float = self.getMontlySummary(MainCategory.NON_UNIQUE, self.getMostRecentMonth())
        total: int | float = non_unique + hong_bao
        return int(total)
    
    def getTaxedTotalIncome(self) -> int:
        total: int | float = self.getMontlySummary(MainCategory.TOTAL_INCOME, self.getMostRecentMonth())
        if isinstance(total, Decimal):
            total = float(total)
        return int(total / 10 * 0.42)
    
    def getRealIncome(self) -> int:
        taxed: int = self.getTaxedTotalIncome()
        non_unique: int | float = self.getNonUnique()
        if isinstance(non_unique, Decimal):
            non_unique = float(non_unique)
        return taxed - (int(non_unique) // 10)
    
    @exception_handler
    def getTotalIncomeTrend(self, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> Dict[Any, Any]:
        def __hot_data_generator(hot_date: Tuple[datetime, ...]):
            for i in hot_date:
                yield self.getDailySummary(MainCategory.DAILY_YINLANG, i)
        # Access archived total income
        res_dict: Dict[Any, Any] = {}
        real_end: datetime = data_process.date_conversion(end, self.__tz, self.__db__tz)
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        sql: str = "SELECT * FROM archived_total_income WHERE 1=1 AND date >= %s AND date <= %s;"
        sql_param: Tuple[datetime, datetime] = (start, real_end)
        cur.execute(sql, sql_param)
        res: tuple = cur.fetchall()
        if res:
            res_dict.update({i[0]: i[1] for i in res})
        # Access hot total income
        sql = "SELECT DISTINCT date FROM income WHERE category = %s;"
        cur.execute(sql, (MainCategory.DAILY_YINLANG.value,))
        res = cur.fetchall()
        if res:
            hot_date: Tuple[datetime, ...] = tuple(i[0] for i in res if i[0] not in res_dict.keys())
        else:
            hot_date: Tuple[datetime, ...] = ()
        hot_data: Tuple[Optional[int], ...] = tuple(i for i in __hot_data_generator(hot_date))
        res_dict.update({hot_date: hot_data})
        return res_dict

    @exception_handler
    def getProductIncomeTrend(self, cat: MainCategory, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> Dict[datetime, Any]:
        res_dict: Dict[datetime, Any] = {}
        real_end: datetime = data_process.date_conversion(end, self.__tz, self.__db__tz)
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        sql: str = "SELECT product,date,income FROM income WHERE 1=1 AND category = %s AND date >= %s AND date <= %s ORDER BY product ASC;"
        cur.execute(sql, (cat.value,start,real_end))
        res: tuple = cur.fetchall()
        if res:
            product = tuple(i[0] for i in res)
            res_dict.update({i:None for i in product})
            for prd in product:
                res_dict[prd] = tuple((i[1],i[2]) for i in res if i[0] == prd)
        return res_dict

    @exception_handler
    def __getCategoryTrend(self, cat: MainCategory, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> Dict[datetime, Any]:
        real_end: datetime = data_process.date_conversion(end, self.__tz, self.__db__tz)
        res_dict: Dict[datetime, Any] = {}
        if cat == MainCategory.TOTAL_INCOME or cat == MainCategory.DAILY_YINLANG:
            return self.getTotalIncomeTrend(start, real_end)
        else:
            cur: pymysql.cursors.Cursor = self.__db.cursor()
            sql: str = "SELECT product,date,income FROM income WHERE 1=1 AND category = %s AND date >= %s AND date <= %s ORDER BY product ASC;"
            cur.execute(sql, (cat.value, start, real_end))
            res: tuple = cur.fetchall()
            if res:
                product = tuple(i[0] for i in res)
                res_dict.update({i:None for i in product})
                for prd in product:
                    res_dict[prd] = tuple((i[1],i[2]) for i in res if i[0] == prd)
            return res_dict
    
    def getNonUniqueTrend(self, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> Dict[datetime, Any]:
        return self.__getCategoryTrend(MainCategory.NON_UNIQUE, start, end)
    
    def getHongBaoTrend(self, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> Dict[datetime, Any]:
        return self.__getCategoryTrend(MainCategory.HONGBAO, start, end)
    
    @exception_handler
    def getProduct(self) -> Tuple[str, ...]:
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        sql: str = "SELECT name FROM product;"
        cur.execute(sql)
        res: tuple = cur.fetchall()
        if res:
            return tuple(i[0] for i in res)
        else:
            return tuple()
    
    @exception_handler
    def getProductSummary(self, product: str, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> int | Any:
        real_end: datetime = data_process.date_conversion(end, self.__tz, self.__db__tz)
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        sql: str = "SELECT SUM(income) FROM income WHERE 1=1 AND product = %s AND date >= start %s date <= %s;"
        cur.execute(sql, (product, start, real_end))
        res: Optional[Tuple[Any, ...]] = cur.fetchone()
        if res:
            return res[0]
        else:
            return 0
        
    @exception_handler
    def getProductSummaryForCategory(self, cat: MainCategory, start: datetime = datetime(1970, 1, 1), end: datetime = datetime.now()) -> Dict[str, Any]:
        real_end: datetime = data_process.date_conversion(end, self.__tz, self.__db__tz)
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        sql: str = "SELECT product,SUM(income) FROM income WHERE 1=1 AND category = %s AND date >= %s AND date <= %s GROUP BY product;"
        cur.execute(sql, (cat.value, start, real_end))
        res: tuple = cur.fetchall()
        if res:
            return {i[0]: i[1] for i in res}
        else:
            return {}
    
    @exception_handler
    def getProductIncomeRatioForCategory(self, cat: MainCategory) -> Dict[str, float]:
        product_summary: Dict[str, Any] = self.getProductSummaryForCategory(cat)
        total: Any = sum(product_summary.values())
        return {prd: round(float(product_summary[prd]) / float(total) * 100, 2) for prd in product_summary.keys()}
    
class Secret:
    _Secret__db: pymysql.Connection
    
    @exception_handler
    def __init__(self, param: Dict[str, Any]) -> None:
        full_param: Dict[str, Any] = {**param, **{'user': 'opstat-authenticator', 'db': 'opstat'}}
        self.__db = pymysql.Connection(**full_param)
    
    @exception_handler
    def verifyUser(self, user: str, password: str, type: str = 'viewer') -> bool:
        cur: pymysql.cursors.Cursor = self.__db.cursor()
        tb_name: str = 'admin' if type == 'admin' else 'viewer'
        col_name: str = 'admin_name' if type == 'admin' else 'viewer_name'
        sql: str = f"SELECT password FROM {tb_name} WHERE 1=1 AND {col_name} = %s;"
        cur.execute(sql, (user,))
        res: Optional[Tuple[Any, ...]] = cur.fetchone()
        if res and password == res[0]:
            return True
        else:
            return False


class Admin(DataSource):
    """
    Admin 类：继承 DataSource，实现数据库的增删查改功能
    支持对 income, product, archived_total_income, admin, viewer 表的操作
    """
    _Admin__db: pymysql.Connection
    
    @exception_handler
    def __init__(self, path: str | Dict[str, Any], type: str = 'mysql') -> None:
        """初始化 Admin 类，使用管理员权限连接数据库"""
        super().__init__(path, type)
        if self.type == 'mysql':
            if not isinstance(path, dict):
                raise TypeError('path must be a dict when using MySQL data source!')
            else:
                # 使用管理员用户重新连接数据库
                full_param: Dict[str, Any] = {**path, **{'user': 'opstat-admin', 'db': 'opstat'}}
                self._Admin__db = pymysql.Connection(**full_param)
    
    # ==================== Product 表操作 ====================
    
    @exception_handler
    def addProduct(self, name: str) -> bool:
        """添加产品"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "INSERT INTO product (name) VALUES (%s);"
            cur.execute(sql, (name,))
            self._Admin__db.commit()
            return True
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to add product: {e}")
            raise
    
    @exception_handler
    def deleteProduct(self, name: str) -> bool:
        """删除产品"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "DELETE FROM product WHERE name = %s;"
            cur.execute(sql, (name,))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to delete product: {e}")
            raise
    
    @exception_handler
    def updateProduct(self, old_name: str, new_name: str) -> bool:
        """更新产品名称"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "UPDATE product SET name = %s WHERE name = %s;"
            cur.execute(sql, (new_name, old_name))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to update product: {e}")
            raise
    
    @exception_handler
    def queryProduct(self, name: Optional[str] = None) -> Tuple[str, ...]:
        """查询产品，如果 name 为 None，返回所有产品"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        if name is None:
            sql: str = "SELECT name FROM product;"
            cur.execute(sql)
        else:
            sql: str = "SELECT name FROM product WHERE name = %s;"
            cur.execute(sql, (name,))
        res: tuple = cur.fetchall()
        return tuple(i[0] for i in res) if res else tuple()
    
    # ==================== Income 表操作 ====================
    
    @exception_handler
    def addIncome(self, category: MainCategory | str, product: str, date: datetime, income: float | int) -> bool:
        """添加收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            cat_value: str = category.value if isinstance(category, MainCategory) else category
            sql: str = "INSERT INTO income (category, product, date, income) VALUES (%s, %s, %s, %s);"
            cur.execute(sql, (cat_value, product, date, income))
            self._Admin__db.commit()
            return True
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to add income: {e}")
            raise
    
    @exception_handler
    def deleteIncome(self, category: MainCategory | str, product: str, date: datetime) -> bool:
        """删除收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            cat_value: str = category.value if isinstance(category, MainCategory) else category
            sql: str = "DELETE FROM income WHERE category = %s AND product = %s AND date = %s;"
            cur.execute(sql, (cat_value, product, date))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to delete income: {e}")
            raise
    
    @exception_handler
    def updateIncome(self, category: MainCategory | str, product: str, date: datetime, income: float | int) -> bool:
        """更新收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            cat_value: str = category.value if isinstance(category, MainCategory) else category
            sql: str = "UPDATE income SET income = %s WHERE category = %s AND product = %s AND date = %s;"
            cur.execute(sql, (income, cat_value, product, date))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to update income: {e}")
            raise
    
    @exception_handler
    def queryIncome(self, category: Optional[MainCategory | str] = None, product: Optional[str] = None, date: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """查询收入记录，可根据类别、产品、日期查询，均为可选参数"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        sql: str = "SELECT category, product, date, income FROM income WHERE 1=1"
        params: List[Any] = []
        
        if category is not None:
            cat_value: str = category.value if isinstance(category, MainCategory) else category
            sql += " AND category = %s"
            params.append(cat_value)
        if product is not None:
            sql += " AND product = %s"
            params.append(product)
        if date is not None:
            sql += " AND date = %s"
            params.append(date)
        
        sql += ";"
        cur.execute(sql, params)
        res: tuple = cur.fetchall()
        return [{'category': i[0], 'product': i[1], 'date': i[2], 'income': i[3]} for i in res] if res else []
    
    # ==================== Archived Total Income 表操作 ====================
    
    @exception_handler
    def addArchivedIncome(self, date: datetime, income: float | int) -> bool:
        """添加存档收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "INSERT INTO archived_total_income (date, income) VALUES (%s, %s);"
            cur.execute(sql, (date, income))
            self._Admin__db.commit()
            return True
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to add archived income: {e}")
            raise
    
    @exception_handler
    def deleteArchivedIncome(self, date: datetime) -> bool:
        """删除存档收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "DELETE FROM archived_total_income WHERE date = %s;"
            cur.execute(sql, (date,))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to delete archived income: {e}")
            raise
    
    @exception_handler
    def updateArchivedIncome(self, date: datetime, income: float | int) -> bool:
        """更新存档收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "UPDATE archived_total_income SET income = %s WHERE date = %s;"
            cur.execute(sql, (income, date))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to update archived income: {e}")
            raise
    
    @exception_handler
    def queryArchivedIncome(self, date: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """查询存档收入记录"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        if date is None:
            sql: str = "SELECT date, income FROM archived_total_income;"
            cur.execute(sql)
        else:
            sql: str = "SELECT date, income FROM archived_total_income WHERE date = %s;"
            cur.execute(sql, (date,))
        res: tuple = cur.fetchall()
        return [{'date': i[0], 'income': i[1]} for i in res] if res else []
    
    # ==================== Admin 表操作 ====================
    
    @exception_handler
    def addAdmin(self, admin_name: str, password: str) -> bool:
        """添加管理员账户"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "INSERT INTO admin (admin_name, password) VALUES (%s, %s);"
            cur.execute(sql, (admin_name, password))
            self._Admin__db.commit()
            return True
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to add admin: {e}")
            raise
    
    @exception_handler
    def deleteAdmin(self, admin_name: str) -> bool:
        """删除管理员账户"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "DELETE FROM admin WHERE admin_name = %s;"
            cur.execute(sql, (admin_name,))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to delete admin: {e}")
            raise
    
    @exception_handler
    def updateAdmin(self, admin_name: str, password: Optional[str] = None, new_name: Optional[str] = None) -> bool:
        """更新管理员信息，可更新密码或用户名"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            if password is not None and new_name is not None:
                sql: str = "UPDATE admin SET password = %s, admin_name = %s WHERE admin_name = %s;"
                cur.execute(sql, (password, new_name, admin_name))
            elif password is not None:
                sql: str = "UPDATE admin SET password = %s WHERE admin_name = %s;"
                cur.execute(sql, (password, admin_name))
            elif new_name is not None:
                sql: str = "UPDATE admin SET admin_name = %s WHERE admin_name = %s;"
                cur.execute(sql, (new_name, admin_name))
            else:
                return False
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
            return cur.rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to update admin: {e}")
            raise
    
    @exception_handler
    def queryAdmin(self, admin_name: Optional[str] = None) -> List[Dict[str, str]]:
        """查询管理员信息"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        if admin_name is None:
            sql: str = "SELECT admin_name, password FROM admin;"
            cur.execute(sql)
        else:
            sql: str = "SELECT admin_name, password FROM admin WHERE admin_name = %s;"
            cur.execute(sql, (admin_name,))
        res: tuple = cur.fetchall()
        return [{'admin_name': i[0], 'password': i[1]} for i in res] if res else []
    
    # ==================== Viewer 表操作 ====================
    
    @exception_handler
    def addViewer(self, viewer_name: str, password: str) -> bool:
        """添加查看者账户"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "INSERT INTO viewer (viewer_name, password) VALUES (%s, %s);"
            cur.execute(sql, (viewer_name, password))
            self._Admin__db.commit()
            return True
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to add viewer: {e}")
            raise
    
    @exception_handler
    def deleteViewer(self, viewer_name: str) -> bool:
        """删除查看者账户"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            sql: str = "DELETE FROM viewer WHERE viewer_name = %s;"
            cur.execute(sql, (viewer_name,))
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to delete viewer: {e}")
            raise
    
    @exception_handler
    def updateViewer(self, viewer_name: str, password: Optional[str] = None, new_name: Optional[str] = None) -> bool:
        """更新查看者信息，可更新密码或用户名"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        try:
            if password is not None and new_name is not None:
                sql: str = "UPDATE viewer SET password = %s, viewer_name = %s WHERE viewer_name = %s;"
                cur.execute(sql, (password, new_name, viewer_name))
            elif password is not None:
                sql: str = "UPDATE viewer SET password = %s WHERE viewer_name = %s;"
                cur.execute(sql, (password, viewer_name))
            elif new_name is not None:
                sql: str = "UPDATE viewer SET viewer_name = %s WHERE viewer_name = %s;"
                cur.execute(sql, (new_name, viewer_name))
            else:
                return False
            self._Admin__db.commit()
            rowcount: int = cur.rowcount
            return rowcount > 0
        except Exception as e:
            self._Admin__db.rollback()
            logging.error(f"Failed to update viewer: {e}")
            raise
    
    @exception_handler
    def queryViewer(self, viewer_name: Optional[str] = None) -> List[Dict[str, str]]:
        """查询查看者信息"""
        cur: pymysql.cursors.Cursor = self._Admin__db.cursor()
        if viewer_name is None:
            sql: str = "SELECT viewer_name, password FROM viewer;"
            cur.execute(sql)
        else:
            sql: str = "SELECT viewer_name, password FROM viewer WHERE viewer_name = %s;"
            cur.execute(sql, (viewer_name,))
        res: tuple = cur.fetchall()
        return [{'viewer_name': i[0], 'password': i[1]} for i in res] if res else []