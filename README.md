# Prueba de volante PXN V900 Gen2 para Linux

Minijuego para **probar y validar el volante PXN V900 Gen2** (USB `36e6:4005`, «LiteStar V900GEN2») en Linux. Comprueba cada control uno a uno y termina con una carrera de 60 segundos.

*A small Linux game to test the PXN V900 Gen2 racing wheel: guided check of every control, vibration test and a 60-second race. The interface is in Spanish.*

![Carrera](docs/carrera.png)

## Qué comprueba

- **Volante:** recorrido completo a ambos lados.
- **Pedales:** qué eje es cada uno y si suben de forma gradual o de golpe.
- **Levas, cruceta y botones A, B, X, Y:** qué número les asigna Linux.
- **Vibración:** tres efectos distintos; tú confirmas si los notas.

El resultado se guarda en `resultado.json`, junto al programa.

![Comprobación guiada](docs/comprobacion.png)

## Uso

Requiere Python 3 y GTK 3. En Ubuntu, Zorin OS o Debian:

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0
git clone https://github.com/DanielFalconGuerra/pxn-v900-gen2-tester.git
cd pxn-v900-gen2-tester
python3 volante_test.py
```

| Tecla | Acción |
|---|---|
| Espacio | Saltar un control que no responde |
| S / N / V | Vibración: sí / no / repetir |
| C | Ir a la carrera con los controles ya validados |
| R | Empezar la comprobación de nuevo |
| F11 / Esc | Pantalla completa / salir |

En la carrera se cambia de marcha con las levas, y la cruceta arriba/abajo ajusta la sensibilidad.

## Quitar la zona muerta (opcional)

Con el driver genérico, Linux aplica una zona muerta de cerca del 6 % a cada lado del centro. La regla udev incluida la pone a 0 cada vez que se conecta el volante:

```bash
sudo apt install joystick
sudo install -m 644 70-pxn-v900gen2.rules /etc/udev/rules.d/
sudo udevadm control --reload
```

Después, reconecta el volante. Para deshacerlo, borra `/etc/udev/rules.d/70-pxn-v900gen2.rules` y reconéctalo.

## Controles detectados

| Control | En Linux |
|---|---|
| Volante | Eje `ABS_X` (0–65535) |
| Acelerador / freno | Ejes `ABS_Z` / `ABS_RZ` |
| Leva derecha / izquierda | Botones 13 / 14 |
| A / B / X / Y | Botones 0 / 1 / 3 / 2 |
| Cruceta | `ABS_HAT0X` / `ABS_HAT0Y` |

## Limitaciones

- **Sin force feedback:** Linux anuncia esos efectos, pero en las pruebas el volante no se movió. Solo vibra.
- **Probado con una sola unidad**, en Zorin OS 18 (Ubuntu 24.04), kernel 7.0 y driver `hid-generic`.
- **Solo busca este modelo.** Para otro volante hay que cambiar la ruta `DEV` en `volante_test.py` y, si usa otros ejes o rangos, adaptar el código.

Proyecto independiente, sin relación con PXN. Hecho con ayuda de Claude Code.
