import re
from datetime import date
from .models import Gasto, MetodoPago, Categoria
from django.db import models

def procesar_entrada_rapida(texto_usuario):
    palabras = texto_usuario.lower().split()
    
    # 1. Extraer Monto
    import re
    monto_match = re.search(r'\d+(\.\d+)?', texto_usuario)
    monto = float(monto_match.group()) if monto_match else 0
    
    # 2. Buscar Método de Pago (Mejorado)
    metodo = None
    # Buscamos en todas las palabras, no solo en la última
    for palabra in palabras:
        metodo_encontrado = MetodoPago.objects.filter(nombre__icontains=palabra).first()
        if metodo_encontrado:
            metodo = metodo_encontrado
            break
            
    # SIEMPRE tener un respaldo (Fallback)
    if not metodo:
        # Intenta obtener el primer método disponible (ej. Efectivo)
        metodo = MetodoPago.objects.first()
        
    # Si de plano no hay NADA en la base de datos, lanzamos un error claro
    if not metodo:
        raise ValueError("Debes crear al menos un Método de Pago en el Admin de Django primero.")

    # 3. Buscar Categoría (Igual que antes)
    categoria = None
    for palabra in palabras:
        cat_encontrada = Categoria.objects.filter(
            models.Q(nombre__icontains=palabra) | 
            models.Q(palabras_clave__icontains=palabra)
        ).first()
        if cat_encontrada:
            categoria = cat_encontrada
            break
    
    if not categoria:
        categoria, _ = Categoria.objects.get_or_create(nombre="Varios")

    # 4. Crear el Gasto
    from datetime import date
    nuevo_gasto = Gasto.objects.create(
        descripcion=texto_usuario,
        monto_total=monto,
        categoria=categoria,
        metodo_pago=metodo, # Ahora garantizamos que no sea NULL
        fecha=date.today()
    )
    
    return nuevo_gasto