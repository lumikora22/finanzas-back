from rest_framework import viewsets, status
from .models import Categoria, MetodoPago, Gasto, AbonoPrestamo, Ingreso
from .serializers import *
from rest_framework.views import APIView
from rest_framework.response import Response
from .services import procesar_entrada_rapida
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.db.models import Sum, F
from datetime import date
from rest_framework import filters
from django.db import transaction
from rest_framework.decorators import action

class GastoViewSet(viewsets.ModelViewSet):
    queryset = Gasto.objects.all().select_related('categoria', 'metodo_pago')
    serializer_class = GastoSerializer
    
    # Agrega DjangoFilterBackend a la lista
    filter_backends = [
        DjangoFilterBackend, 
        filters.SearchFilter, 
        filters.OrderingFilter
    ]
    
    # Define qué campos se pueden filtrar por URL
    # Asegúrate de que estos nombres coincidan con los que envías en el JS
    filterset_fields = ['metodo_pago', 'categoria', 'es_msi', 'es_prestamo_familiar', 'pagado']
    
    # Para que el buscador de texto funcione:
    search_fields = ['descripcion']
    ordering_fields = ['fecha', 'monto_total']

    @action(detail=False, methods=['post'])
    def liquidar_masivo(self, request):
        ids = request.data.get('ids', [])
        ingreso_id = request.data.get('ingreso_id')
        ingreso = Ingreso.objects.get(id=ingreso_id)
        
        gastos = Gasto.objects.filter(id__in=ids)
        total_a_descontar = 0
        
        for gasto in gastos:
            if gasto.es_msi:
                # Si es MSI, solo sumamos un mes
                if gasto.meses_pagados < gasto.meses_totales:
                    gasto.meses_pagados += 1
                    # Solo se marca como pagado si este era el último mes
                    if gasto.meses_pagados == gasto.meses_totales:
                        gasto.pagado = True
                    # Calculamos la cuota mensual para descontar del ingreso
                    total_a_descontar += (gasto.monto_total / gasto.meses_totales)
            else:
                # Si es gasto normal, se paga completo
                gasto.pagado = True
                total_a_descontar += gasto.monto_total
                
            gasto.save()
            
        ingreso.monto -= total_a_descontar
        ingreso.save()
        return Response({'status': 'ok'})

class IngresoViewSet(viewsets.ModelViewSet):
    queryset = Ingreso.objects.all()
    serializer_class = IngresoSerializer

    def create(self, request, *args, **kwargs):
        # 1. Intentamos obtener los datos del abono
        monto = request.data.get('monto')
        
        # 2. Lógica de "Efectivo" automática
        # Buscamos un ingreso donde la fuente sea 'Efectivo'
        ingreso_efectivo, created = Ingreso.objects.get_or_create(
            fuente='Efectivo',
            defaults={
                'monto': 0,
                'donde_esta': 'Cartera',
                'rendimiento_anual_esperado': 0,
                'fecha_ingreso': timezone.now().date()
            }
        )

        # 3. Actualizamos el monto del ingreso existente o nuevo
        ingreso_efectivo.monto += Decimal(monto)
        ingreso_efectivo.save()

        serializer = self.get_serializer(ingreso_efectivo)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

class MetodoPagoViewSet(viewsets.ModelViewSet):
    queryset = MetodoPago.objects.all()
    serializer_class = MetodoPagoSerializer

class CategoriaViewSet(viewsets.ModelViewSet):
    queryset = Categoria.objects.all().order_by('nombre')
    serializer_class = CategoriaSerializer

class AbonoPrestamoViewSet(viewsets.ModelViewSet):
    queryset = AbonoPrestamo.objects.all()
    serializer_class = AbonoPrestamoSerializer

class QuickEntryView(APIView):
    def post(self, request):
        texto = request.data.get('entry', '')
        try:
            gasto_creado = procesar_entrada_rapida(texto)
            return Response({
            "mensaje": "Gasto anotado con éxito",
            "monto": gasto_creado.monto_total,
            "categoria": gasto_creado.categoria.nombre,
            "metodo": gasto_creado.metodo_pago.nombre
            }, status=201   )
        except Exception as e:
            return Response({"error": str(e)}, status=400)
        
@api_view(['GET'])
def resumen_notificaciones(request):
    # Contamos gastos de familiares que aún tienen saldo pendiente
    pendientes = 0
    prestamos = Gasto.objects.filter(es_prestamo_familiar=True)
    
    for p in prestamos:
        total_abonado = p.abonos.aggregate(Sum('monto_abonado'))['monto_abonado__sum'] or 0
        if total_abonado < p.monto_total:
            pendientes += 1
            
    return Response({
        "deudas_familiares": pendientes
    })

@api_view(['GET'])
def comparativa_mensual(request):
    hoy = date.today()
    # Totales del mes actual
    total_ingresos = Ingreso.objects.filter(fecha_ingreso__month=hoy.month).aggregate(Sum('monto'))['monto__sum'] or 0
    total_gastos = Gasto.objects.filter(fecha__month=hoy.month).aggregate(Sum('monto_total'))['monto_total__sum'] or 0
    
    # Desglose por categorías para la gráfica de dona
    gastos_por_cat = Gasto.objects.filter(fecha__month=hoy.month).values('categoria__nombre').annotate(total=Sum('monto_total'))

    return Response({
        "ingresos": total_ingresos,
        "gastos": total_gastos,
        "balance": total_ingresos - total_gastos,
        "categorias": gastos_por_cat
    })

@api_view(['GET'])
def dashboard_stats(request):
    hoy = date.today()
    # 1. Totales
    ingresos = Ingreso.objects.filter(fecha_ingreso__month=hoy.month).aggregate(Sum('monto'))['monto__sum'] or 0
    gastos = Gasto.objects.filter(fecha__month=hoy.month).aggregate(Sum('monto_total'))['monto_total__sum'] or 0
    
    # 2. Próximos MSI (Lo que toca pagar este mes)
    msi_del_mes = Gasto.objects.filter(es_msi=True).aggregate(Sum('monto_total'))['monto_total__sum'] or 0 # Lógica simplificada
    
    # 3. Tarjetas con corte próximo
    tarjetas_proximas = MetodoPago.objects.filter(tipo='TC').order_by('dia_corte')[:3]
    
    return Response({
        "resumen": {
            "ingresos": ingresos,
            "gastos": gastos,
            "balance": ingresos - gastos,
            "msi_cuota": msi_del_mes # Aquí podrías calcular la suma d e MSI de todos los MSI del mes
        },
        "tarjetas": MetodoPagoSerializer(tarjetas_proximas, many=True).data
    })  