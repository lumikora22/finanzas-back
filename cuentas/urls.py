from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import GastoViewSet, IngresoViewSet, MetodoPagoViewSet, CategoriaViewSet, AbonoPrestamoViewSet, QuickEntryView, resumen_notificaciones, comparativa_mensual, dashboard_stats

router = DefaultRouter()
router.register(r'gastos', GastoViewSet)
router.register(r'ingresos', IngresoViewSet)
router.register(r'metodos-pago', MetodoPagoViewSet)
router.register(r'categorias', CategoriaViewSet)
router.register(r'abonos-prestamo', AbonoPrestamoViewSet)

urlpatterns = [
    path('', include(router.urls)),
    path('quick-entry/', QuickEntryView.as_view(), name='quick-entry'),
    path('resumen-notificaciones/', resumen_notificaciones, name='resumen-notificaciones'),
    path('comparativa-mensual/', comparativa_mensual, name='comparativa-mensual'),
    path('dashboard-stats/', dashboard_stats, name='dashboard-stats'),
]