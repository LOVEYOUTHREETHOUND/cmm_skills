"""Daily-report collectors package.

每个 collector 是独立模块，导出 `collect(start, end, prefs) -> dict`。
返回的 dict 会被聚合到最终输出的顶层字段。
"""
