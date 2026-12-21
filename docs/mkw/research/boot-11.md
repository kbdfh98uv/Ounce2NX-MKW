# Mario Kart World 1.8.0 en Switch V1, arranque once

La consola ejecutó el runtime `7fb47c1b950c3aad` con los cinco módulos de la actualización 917504, 21 parches y 195 palabras auxiliares. El último registro termina en una consulta de la cámara USB. **Sigue sin confirmarse un fotograma presentado por el juego.** El contador inicial incluye el fondo negro del runtime. Se registraron pausas de 15 y 75 segundos sin otra presentación.

## Qué cambió en la consola

La columna anterior corresponde a la ejecución de `prev.log` que acompañaba a este registro. Usó el mismo runtime que el [arranque diez](boot-10.md), pero su parada fue distinta.

| Medida | Anterior, `88feb08ccf1597ba` | Actual, `7fb47c1b950c3aad` |
| --- | --- | --- |
| Cola 1 en el envío 128 | 882 dibujos, 370 errores acumulados de deko3d | 897 dibujos, 0 errores acumulados de deko3d |
| Última muestra de esa cola | Envío 128 | Envío 512, 339.363 registros, 2.049 dibujos, 0 omitidos contabilizados, 0 errores de deko3d |
| Pool 2 de salida | 95 MiB | 11 MiB, tres imágenes de 1280×720 |
| Pool 14 de 285 MiB | 285 MiB mapeados | 17 MiB mapeados |
| Memoria recuperada y libre al final | 96 MiB en 12 pasadas, 59 MiB libres | 132 MiB en 28 pasadas, 70 MiB libres, mínimo observado de 68 MiB |
| Hilos | 91/96 máximo muestreado, 94 creaciones, 93 inicios | Mismos valores, cero fallos de creación o inicio en el registro |
| Parada | Lectura de RomFS con resultado 0xd401, luego svcBreak | Aborto de datos en MAIN+0x25a6ac, hilo 2606 |

Los dos pools suman 352 MiB menos en esas muestras. Las ejecuciones se detuvieron en puntos diferentes. No se puede deducir una reducción equivalente del pico total ni descartar un futuro límite de hilos.

Se montaron las seis partes de la RomFS de 23.500.548.960 bytes y se indexaron 11.581 shaders. Las seis claves guardadas coinciden con tres shaders de vértices y tres de fragmentos del inventario local. El último contador periódico de cargas informó cuatro, sin ausencias ni exceso de memoria temporal en esa muestra. No hay validación en Maxwell de los 30 NDSR, mesh o task a partir de esos datos.

## Por qué se desreferenció cero

Se cotejaron el registro, los índices, la decompilación y el texto ejecutable de MAIN con Build ID `d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000`. Todos los desplazamientos son relativos al módulo. Se conservan los [cambios del cuarto arranque](../fourth-boot-2026-12-10.md) que evitan abrir el servicio USB incompatible y crean un evento real del SDK.

- El único salto directo al constructor de contexto en +0xcdebc0 está en +0xcdc344 y se omite en el perfil sin conexión. La escritura identificada en +0xcdecdc deja de ejecutarse. La entrada +0x36f4148 apunta a la variable de contexto +0x378ecb8. El identificador en +0x378ec98 es otra variable.
- En +0x259fb8 el juego prueba el primer formato aunque no haya sala de GameChat. La lectura en +0x25a69c obtiene el contexto nulo. En +0x25a6ac la carga de la tabla virtual usa x0 igual a cero. Coinciden LR +0x259fbc, FAR 0, x1 +0x2dc32a4 y x8 +0x378ec98. El fallo es anterior a la llamada virtual.
- Se verificaron doce llamadas directas al sondeo en +0x25a680, repartidas entre tres grupos de cuatro. Dos usan la misma lista de formatos. La función de apertura en +0x1c6b630 tiene cuatro llamadas y la misma dependencia. Las operaciones posteriores de captura y cierre dependen del estado de apertura y se mantienen.

## Candidato doce

Los dos cambios nuevos de MAIN proceden del análisis de esta versión. El antecedente de cámara de [mkw-recomp](https://github.com/adriadam10/mkw-recomp/blob/5675ef1598637ced4f81ca9067e44956a81991ea/recomp/patches-mkw-180.txt) cubría el contexto inicial. Las dos guardas se implementaron en [ensamblador propio](../../../games/mario-kart-world/versions/917504/asm/03-offline-camera.s).

| Sitio | Original | Reemplazo reubicable | Con contexto | Sin contexto |
| --- | --- | --- | --- | --- |
| +0x25a6ac | `0xf9400008` | `b:cave+0x40` | Carga original, vuelve a +0x25a6b0 | w0 = 0x7c4, vuelve a +0x25a6b8 |
| +0x1c6b660 | `0xf9400008` | `b:cave+0x54` | Carga original, vuelve a +0x1c6b664 | w0 = 0x7c4, vuelve a +0x1c6b670 |

Ambas funciones reconocen explícitamente el resultado no exitoso `0x7c4`. No se le asigna un nombre oficial. Se mantienen la validación de resultados de MAIN, las llamadas de servicio cuando hay contexto y las rutas fatales ante errores inesperados. Al agotar los formatos, MAIN marca la cámara como no disponible. El ayudante en +0x2995000 termina con el byte de salida en cero, sin marcar apertura ni escribir el identificador. El estado en +0x2994bb0 agota los reintentos y pasa a 0. La ruta de éxito conserva el estado 3.

### Protecciones de memoria

En la ejecución anterior una lectura de 0x45c700 bytes en el desplazamiento 0x2d0cf5690 devolvió 0xd401. La imagen empaquetada se lee en operaciones de hasta 4 MiB, que reutilizan el mensaje TLS. Durante esas operaciones la recuperación de memoria podía perder de vista la parte pendiente del destino del juego. Ahora se excluye el rango original de IStorage durante toda la llamada. Se conservan los errores reales y se distingue en el registro un rechazo del kernel al enviar IFile. El registro anterior no identifica por sí solo la causa de 0xd401 ni demuestra daños en la SD.

En el arranque once, los pools 2574, 2593 y 2596 de 36, 4 y 100 KiB fueron rechazados por la reserva normal de 128 MiB. La textura 30962 terminó blanca. El perfil permite intentar estos mapeos después de recuperar memoria. Solo admite el pool completo, sin alias, con flags 0x21, bloques de 64 KiB y tamaño de hasta 128 KiB. Exige que la última muestra deje 80 MiB tras el cargo y limita el gasto adicional acumulado a 512 KiB en todo el proceso. Cuenta todos los bloques tocados, incluidos los parciales, antes de mapear. Los intentos fallidos consumen presupuesto y propagan el error. Los tres casos medidos suman como máximo 320 KiB con esta regla. El límite se refiere al respaldo de estos pools. El resto del proceso puede seguir consumiendo RAM. La política de ventanas compartidas se mantiene.

## Verificación y actualización

- `make check-cave`, `make check-public`, `make -C app FRONT=game` y las pruebas de perfil, memoria, RomFS, NVN, devolución de páginas y VP9 comprueban la compilación y las rutas ejercitadas.
- `python3 -I tests/profile/verify_mkw_workers.py EXEFS --stress` verifica los 15 segmentos y las 23 instrucciones originales. Con el material local se reprodujeron el fallo observado y el segundo acceso potencial al restaurar las dos instrucciones originales. Se ejecutaron las rutas corregidas de MAIN con contexto ausente, servicio simulado con éxito, error reconocido y error fatal, ocho formatos, limpieza de estados anteriores y reintentos. Las pruebas de CPU no simulan el rendimiento de la consola.
- El NSP del candidato y su `game.ini` son una pareja de **23 parches y 205 palabras auxiliares**. Con el juego cerrado, conservar la pareja anterior fuera del árbol de juegos activo. Crear e instalar el título nuevo con el mismo ID y actualizar `switch/ounce2nx/games/mario-kart-world/game.ini`. Se mantienen los módulos, las seis partes ya verificadas, el paquete de shaders y los ajustes personales. No hace falta regenerar los vídeos.
- Falta evidencia física de que el título supere el sondeo, mantenga RAM suficiente, respalde las texturas y presente una imagen propia. Los envíos de comandos, por sí solos, no demuestran una imagen visible ni acceso al menú.
