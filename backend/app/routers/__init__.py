"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from app.routers import resource, retest

# 通用资源路由在前；复测专用多段路径与通用动态路由不冲突，额外路由器挂在其后。
ROUTERS = [resource, retest]
