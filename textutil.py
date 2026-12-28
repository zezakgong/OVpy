"""两套配置解析器共用的小工具：判断 / 切分 key:value 行。"""


def is_kv_line(line):
    return ':' in line or '：' in line


def split_kv(line):
    sep = '：' if '：' in line else ':'
    key, value = line.split(sep, 1)
    return key.strip(), value.strip()


def header_like(line, nxt):
    """这行像不像一个渠道段落标题。

    判据：自己没冒号、下一行是 key：value、且下一行的 key 不是 id
    ——广告名后面跟的正是「ID：…」，所以两行格式不会被误判成标题。

    段落标题认不出来时必须清掉当前渠道，否则它下面的 应用ID / 外部插屏 会被
    算到上一个渠道头上：pangle 写成「穿山甲」时，pangle 的插屏 ID 会直接盖掉
    topon 的，目标分组缺失、源分组还拿错了值，全程无任何提示。

    key 要按 split_kv 取出来比对，不能用 startswith('ID')：写成「id : xxx」
    （冒号前带空格）时前缀判断会失手，把广告名当成标题、顺手把渠道清掉。
    """
    if not nxt or is_kv_line(line) or not is_kv_line(nxt):
        return False
    return split_kv(nxt)[0].lower() != 'id'
