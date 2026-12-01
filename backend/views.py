import os
import random
import json
import cv2
import numpy as np
import time
from collections import deque
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import F
from backend.models import Personaje, PersonajeSeleccionado, Pared
from backend.generar_imagen.Jugador import Jugador

celda =30
colum, filas = 41, 21
W, H = colum * celda, filas * celda #resolucion
color_fondo = (0, 0, 0)
color_pared = (125, 0, 125)
IMG_PERDER = "static/Dead.png"
IMG_GANAR = "static/ganador.png"
IMG_TESORO = "static/Tesoro.png"
retraso_seguidor = 1.0     
vel_jugador = 0.15       
vel_fantasma_min, vel_fantasma_max = 0.25, 0.5  
r_vision = 5
mov = {"w": (0, -1), "s": (0, 1), "a": (-1, 0), "d": (1, 0)}

PATH = os.getcwd()
_cache = {}
def cargar_imagen(nombre, ancho, alto):
    clave = (nombre, ancho, alto)
    if clave not in _cache:
        im = cv2.imread(os.path.join(PATH, nombre))
        _cache[clave] = None if im is None else cv2.resize(im, (ancho, alto))
    return _cache[clave]

def dibujar_laberinto_en_imagen(img, grid):
    for y, fila in enumerate(grid):
        for x, valor in enumerate(fila):
            if valor == 1:
                cv2.rectangle(img, (x * celda, y * celda),
                              ((x + 1) * celda, (y + 1) * celda), color_pared, -1)
# Matriz laberinto
def crear_matriz_laberinto(ancho_celdas, alto_celdas):
    w = ancho_celdas if ancho_celdas % 2 != 0 else ancho_celdas + 1
    h = alto_celdas if alto_celdas % 2 != 0 else alto_celdas + 1
    
    grid = [[1 for _ in range(w)] for _ in range(h)]
    
    def obtener_vecinos(x, y):
        vecinos = []
        direcciones = [(0, -2), (0, 2), (-2, 0), (2, 0)]
        for dx, dy in direcciones:
            nx, ny = x + dx, y + dy
            if 0 < nx < w - 1 and 0 < ny < h - 1:
                if grid[ny][nx] == 1:
                    vecinos.append((nx, ny, dx // 2, dy // 2))
        return vecinos

    stack = [(1, 1)]
    grid[1][1] = 0

    while stack:
        x, y = stack[-1]
        vecinos = obtener_vecinos(x, y)
        if vecinos:
            nx, ny, pdx, pdy = random.choice(vecinos)
            grid[y + pdy][x + pdx] = 0
            grid[ny][nx] = 0
            stack.append((nx, ny))
        else:
            stack.pop()
            
    return grid


def agregar_ciclos(grid, prob=0.12):
    for y in range(1, len(grid) - 1):
        for x in range(1, len(grid[0]) - 1):
            if grid[y][x] == 1:
                horiz = grid[y][x-1] == 0 and grid[y][x+1] == 0
                vert = grid[y-1][x] == 0 and grid[y+1][x] == 0
                if (horiz or vert) and random.random() < prob:
                    grid[y][x] = 0
def distancias(grid, inicio):
    dist = {inicio: 0}
    q = deque([inicio])
    while q:
        x, y = q.popleft()
        for dx, dy in mov.values():
            n = (x + dx, y + dy)
            if grid[n[1]][n[0]] == 0 and n not in dist:
                dist[n] = dist[(x, y)] + 1
                q.append(n)
    return dist

def elegir_tesoro(grid, inicio):
    dist = distancias(grid, inicio)
    lejos = max(dist.values()) * 0.7
    return random.choice([c for c, d in dist.items() if d >= lejos])

def pos_seguidor(hist, ahora):
    """Índice del historial donde estabas hace 'retraso_seguidor' segundos."""
    idx = None
    for i, (t, hx, hy) in enumerate(hist):
        if t <= ahora - retraso_seguidor:
            idx = i
        else:
            break
    return idx

def te_atrapan(pos, seguidor, fantasmas):
    return pos == seguidor or any(tuple(f['pos']) == pos for f in fantasmas)

def esquinas(grid):
    w, h = len(grid[0]), len(grid)
    return [(w - 2, 1), (1, h - 2), (w - 2, h - 2)]  

# --- ENDPOINT 1: Selección de personaje (Vista HTML) ---
def seleccion_personaje(request):
    personajes_db = Personaje.objects.all()
    personajes = []
    
    for p in personajes_db:
        foo = {
            "id": p.id,
            "nombre": p.nombre,
            "imagen_url": p.imagen.url
        }
        personajes.append(foo)
        
    ps = PersonajeSeleccionado.objects.first()
    personaje_seleccionado = None
    if ps and ps.seleccionado:
        personaje_seleccionado = {
            "nombre": ps.seleccionado.nombre,
            "imagen_url": ps.seleccionado.imagen.url
        }
    
    return render(request, "seleccion_personaje.html", {
        "personajes": personajes, 
        "personaje_seleccionado": personaje_seleccionado
    })


# --- ENDPOINT 2: Guardar personaje seleccionado (POST) ---
@require_POST
def seleccionar_personaje(request, id):
    personaje = get_object_or_404(Personaje, id=id)
    ps = PersonajeSeleccionado.objects.first()
    if ps:
        ps.seleccionado = personaje
        ps.save()
    else:
        PersonajeSeleccionado.objects.create(seleccionado=personaje)
    return JsonResponse({"id": personaje.id, "nombre": personaje.nombre})


# --- ENDPOINT 3: Generador de imagen con OpenCV y laberinto aleatorio ---
def generar_imagen(request):
    ps = PersonajeSeleccionado.objects.first()
    if not ps or not ps.seleccionado:
        return HttpResponse("No hay personaje seleccionado", status=400)
    p = ps.seleccionado
    s = request.session

    tam = celda - 8
    try:
        sprite = cv2.resize(cv2.imread(PATH + p.imagen.url), (tam, tam))
    except Exception:
        sprite = np.zeros((tam, tam, 3), dtype=np.uint8)

    if 'laberinto' not in s or request.GET.get("nuevo_juego") == "1":
        s['t_inicio'] = time.time()
        grid = crear_matriz_laberinto(colum, filas)
        agregar_ciclos(grid)
        s['laberinto'] = grid
        s['pos'] = [1, 1]
        s['tesoro'] = list(elegir_tesoro(grid, (1, 1)))
        s['historial'] = [[time.time(), 1, 1]]
        s['mov'] = None            
        s['siguiente'] = None           
        s['t_mov'] = time.time()
        s['fantasmas'] = [{'pos': [x, y], 'prev': None, 't': time.time(),
                           'vel': random.uniform(vel_fantasma_min, vel_fantasma_max)}
                          for x, y in esquinas(grid)]
        s['estado'] = 'jugando'

    grid = s['laberinto']
    cx, cy = s['pos']
    tesoro = tuple(s['tesoro'])
    estado = s['estado']
    sombra = None
    ahora = time.time()

    if estado == 'jugando':
        tecla = request.GET.get("tecla", "")
        if tecla in mov:
            s['siguiente'] = tecla                    
            if s['mov'] is None:
                s['t_mov'] = ahora - vel_jugador   # arranca de inmediato
        elif s['mov'] is None and s['siguiente'] is None:
            s['t_mov'] = ahora                     # quieto

        hist = s['historial']
        idx0 = pos_seguidor(hist, ahora)
        seg0 = (hist[idx0][1], hist[idx0][2]) if idx0 is not None else None
        fant = s['fantasmas']

        # --- el personaje sigue avanzando solo en su última movección ---
        pasos = 0
        while estado == 'jugando' and ahora - s['t_mov'] >= vel_jugador and pasos < 2:
            s['t_mov'] += vel_jugador
            pasos += 1
            if s['siguiente']:                          
                ndx, ndy = mov[s['siguiente']]
                if grid[cy + ndy][cx + ndx] == 0:
                    s['mov'], s['siguiente'] = s['siguiente'], None
            if s['mov']:
                ddx, ddy = mov[s['mov']]
                if grid[cy + ddy][cx + ddx] == 0:  
                    cx, cy = cx + ddx, cy + ddy
                else:
                    s['mov'] = None                # stop
            if s['mov'] is None:
                s['siguiente'] = None
            if (cx, cy) == tesoro:
                estado = 'ganaste'
            elif te_atrapan((cx, cy), seg0, fant):
                estado = 'perdiste'
        s['pos'] = [cx, cy]

        #fantasma asesino
        hist.append([ahora, cx, cy])
        idx = pos_seguidor(hist, ahora)
        if idx is not None:
            sombra = (hist[idx][1], hist[idx][2])
            hist = hist[idx:]                      
        s['historial'] = hist

        # f random
        for f in fant:
            if ahora - f['t'] >= f['vel']:
                ax, ay = f['pos']
                opciones = [(ax + ddx, ay + ddy) for ddx, ddy in mov.values()
                            if grid[ay + ddy][ax + ddx] == 0]
                sin_volver = [o for o in opciones if list(o) != f['prev']]
                nuevo = random.choice(sin_volver or opciones)
                f['prev'] = [ax, ay]
                f['pos'] = list(nuevo)
                f['t'] = ahora
        s['fantasmas'] = fant

        if estado == 'jugando' and te_atrapan((cx, cy), sombra, fant):
            estado = 'perdiste'
        s['estado'] = estado

    # --- dibujo ---
    img = np.full((H, W, 3), color_fondo, dtype=np.uint8)
    dibujar_laberinto_en_imagen(img, grid)
    # tesoro
    tam_t = celda - 6
    img_t = cargar_imagen(IMG_TESORO, tam_t, tam_t)
    tx, ty = tesoro[0]*celda + 3, tesoro[1]*celda + 3
    if img_t is not None:
        img[ty:ty+tam_t, tx:tx+tam_t] = img_t
    else: 
        cv2.rectangle(img, (tx, ty), (tx + tam_t, ty + tam_t), (0, 0, 255), -1)
    if sombra:
        cv2.circle(img, (sombra[0]*celda + celda//2, sombra[1]*celda + celda//2),
                   celda//2 - 2, (200, 50, 200), -1)          # el que te sigue
    for f in s['fantasmas']:
        fx, fy = f['pos']
        cv2.circle(img, (fx*celda + celda//2, fy*celda + celda//2),
                   celda//2 - 2, (255, 150, 0), -1)           # los aleatorios

    # personaje
    px, py = cx*celda + 4, cy*celda + 4
    img[py:py+tam, px:px+tam] = sprite

    # niebla
    if estado == 'jugando':
        mask = np.zeros((H, W), dtype=np.uint8)
        cv2.circle(mask, (cx*celda + celda//2, cy*celda + celda//2),
                   r_vision * celda, 255, -1)
        img = np.where(mask[..., None] == 255, img, 25).astype(np.uint8)
    else:
        fin = cargar_imagen(IMG_PERDER if estado == 'perdiste' else IMG_GANAR, W, H)
        if fin is not None:
            img = fin.copy()
        else:
            txt = "GANASTE!" if estado == 'ganaste' else "TE ATRAPO LA SOMBRA"
            cv2.putText(img, txt, (W//2 - 250, H//2), cv2.FONT_HERSHEY_SIMPLEX,
                        1.6, (0, 0, 255), 4)
    ok, buffer = cv2.imencode(".jpg", img)
    resp = HttpResponse(buffer.tobytes(), content_type="image/jpeg")
    resp['X-Estado'] = estado
    return resp

def tablero(request):
    return render(request, "tablero.html")