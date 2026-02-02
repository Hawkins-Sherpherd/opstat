import inspect
from functools import wraps

def check_day_param(_func=None, *, param_name: str = 'day', min_value: int = 1, max_value: int = 31):
    """
    装饰器：校验指定参数为整数并在范围 [min_value, max_value] 内。

    支持用法：
    - @check_day_param
    - @check_day_param()
    - @check_day_param(param_name='d', min_value=1, max_value=31)
    """
    def decorator(func):
        sig = inspect.signature(func)
        if param_name not in sig.parameters:
            raise TypeError(f"Parameter '{param_name}' not found in function '{func.__name__}' signature")

        @wraps(func)
        def wrapper(*args, **kwargs):
            bound = sig.bind_partial(*args, **kwargs)

            if param_name in bound.arguments:
                val = bound.arguments[param_name]
            else:
                # 尝试使用参数的默认值（若存在），不存在则视为缺失
                param = sig.parameters[param_name]
                if param.default is inspect._empty:
                    raise ValueError(f"Missing required parameter '{param_name}' for function '{func.__name__}'")
                val = param.default

            # 排除 bool（bool 是 int 的子类但通常不应视为整数输入）
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError(f"Parameter '{param_name}' must be an integer between {min_value} and {max_value}, got {val!r}")

            if not (min_value <= val <= max_value):
                raise ValueError(f"Parameter '{param_name}' must be between {min_value} and {max_value}, got {val!r}")

            return func(*args, **kwargs)

        return wrapper

    if _func is None:
        return decorator
    else:
        return decorator(_func)