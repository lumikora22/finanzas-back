from django.contrib import admin
from .models import Categoria, MetodoPago, Gasto, AbonoPrestamo, Ingreso
# Register your models here.


admin.site.register(Categoria)
admin.site.register(MetodoPago)
admin.site.register(Gasto)
admin.site.register(AbonoPrestamo)
admin.site.register(Ingreso)