# Qué aporta Ounce2NX 0.1.5 a Mario Kart World 1.8.0

> [!NOTE]
> **Registro histórico — proyecto discontinuado (2026-12-27).** Este documento conserva la evidencia y las limitaciones de su momento; las tareas pendientes no son planes activos. Véase el [estado final del proyecto](../final-status.md).

Revisión del 17 de diciembre de 2026 para Switch V1 de 4 GiB. **Integración parcial.** El cambio más importante para MKW está en el enlace de programas NVN. El juego usa una máscara que podía hacer que el controlador tomara un programa gráfico por uno de cómputo. Esto afecta la ruta de dibujo. El fallo de CPU del noveno arranque tiene [otra causa documentada](native-core-budget.md).

## Comparación reproducible

El ZIP de la rama principal del original tenía SHA-256 `126a5a1b463f3596f35dcad19972840fc695e7c2439516f879b5322ff772117f`. La comprobación de CRC pasó. Se quitaron los nombres de la carpeta raíz al comparar y los 1.063 archivos coincidieron en nombre y contenido con [traumzip/Ounce2NX en 472bae8](https://github.com/traumzip/Ounce2NX/tree/472bae88f3b8a8c6c92d10a22a0254917e63c1ae).

La base común era `77a4656`. Desde ella había 310 commits propios de `aab5a74` y cinco del original. El original modificó 254 archivos. Al intentar la fusión completa en un árbol de trabajo separado aparecieron 39 archivos en conflicto y 199 bloques de conflicto con el formato `diff3`. La fusión de los dos primeros commits en `7f01b92` tiene a `aab5a74` y `c639df2` como padres. Los tres commits siguientes siguen pendientes de fusión completa. Con `873f83e` quedan 38 archivos en conflicto al simularla.

Para repetir la comparación desde un clon que tenga ambas historias, se puede ejecutar lo siguiente. El último comando termina con código 1 cuando hay conflictos y deja intacto el directorio de trabajo.

```sh
original=472bae88f3b8a8c6c92d10a22a0254917e63c1ae
git fetch --no-tags https://github.com/traumzip/Ounce2NX.git "$original"
git merge-base aab5a74 "$original"
git rev-list --left-right --count aab5a74..."$original"
git diff --shortstat aab5a74..."$original"
git merge-tree --write-tree --name-only 873f83e "$original"
```

## Decisión por commit

| Original | Qué se incorporó o descartó |
| --- | --- |
| [de39415](https://github.com/traumzip/Ounce2NX/commit/de394156804dc5a0293531ac8360d123774d09cf) | Fusionado. El fork ya admitía los índices de textura y sampler antes del mip en `TextureQuerySize`. Se conservó el test Ampere y la ruta de traducción mesh del fork. |
| [c639df2](https://github.com/traumzip/Ounce2NX/commit/c639df25b10ca6306aac830cb8421ed365f4a2ea) | Fusionado. El extractor acepta archivos KPKA y Unreal. Son formatos de otros motores. Se verificó que la detección preserve los archivos de Nintendo. |
| [5afa1fe](https://github.com/traumzip/Ounce2NX/commit/5afa1fefc43103fa72bd525e801b98d5f0486e91) | Se adaptaron las lecturas directas del paquete en `ce5e89e` y la búsqueda GLSLC y las correcciones de archivos en `969aeff`. Se mantienen los ajustes de resolución, textura y presentación propios de MKW. |
| [2f5624c](https://github.com/traumzip/Ounce2NX/commit/2f5624c509402592e2148f9c587c0a84596cd10a) | Revisa el limitador, las sombras y las texturas de Mario Tennis Fever. No hay un cambio de runtime compartido que trasladar. Alterar la cadencia de simulación requiere validar la entrega de trabajo aun en cuadros que no se muestran. |
| [472bae8](https://github.com/traumzip/Ounce2NX/commit/472bae88f3b8a8c6c92d10a22a0254917e63c1ae) | Se adaptaron `src/runtime/nvn_dk.c` en `e77c56e`, el lector de primitivas de `tools/shaders/o2n_shextract.py` en `969aeff` y la exclusión entre consumidores del registro de `src/runtime/logfile.c` en `873f83e`. El soporte experimental de Bananza queda en el original. |

El código adaptado de Ounce2NX mantiene la licencia MIT del [proyecto](../../../LICENSE). El lector de primitivas procede de nxnative a través de Ounce2NX, con su [aviso MIT](../../../tools/shaders/LICENSE-nxnative.txt). El traductor conserva los avisos de [Ryujinx](../../../third_party/ryujinx-shader/README.md).

## Por qué afecta al dibujo de MKW

- En el MAIN de la actualización 917504, 13 sitios de llamada a `nvnCommandBufferBindProgram` eligen entre `0x20` y `0xff`. El ensayo privado ejecuta los dos caminos de cada selector bajo Unicorn y se detiene al entrar en el SDK. También ejecuta el SDK en `+0x682300` con cuatro combinaciones sintéticas. El programa gráfico con `0xff` deja su palabra en el búfer de comandos y el de cómputo produce el registro de control 8.
- En el ELF anterior, `dkCmdBufBindShaders` prueba el bit 5 antes de procesar la máscara gráfica. Con ese bit toma el primer puntero como shader de cómputo. El fork enviaba una única lista incluso con una máscara mixta. También podía llamar a cómputo con cero elementos. Se reprodujeron ambos incumplimientos antes del cambio.
- El adaptador separa las llamadas, conserva el programa de cómputo previo cuando una máscara amplia corresponde a gráficos y actualiza la restauración de mesh sólo para las etapas emitidas. Un shader que excede el espacio temporal sigue la política de la cola correspondiente. El test de C cubre también las barreras, la desasignación explícita y la falta de espacio.
- En el ELF nuevo se ejecutó `bind_program` con los 256 valores de máscara y tres programas sintéticos. Las 768 combinaciones pasaron. Se capturan los argumentos en la entrada de deko3d. La ejecución de los comandos por la GPU queda fuera del ensayo.

## Extracción y lecturas del paquete

MAIN referencia `Lib/sead/primitive_renderer/primitive_drawer_nvn2_shader.bin`. Se verificaron las referencias en `MAIN+0xb87b5c` y `MAIN+0xb87b70`. El lector valida los cuatro intervalos y ambas etapas antes de registrar el par VS/PS. Se cubrieron archivos sueltos, SARC anidado, solapamientos y truncamiento con datos sintéticos. La presencia de la ruta en MAIN no prueba que ese archivo sea necesario para el primer fotograma.

La búsqueda de una firma de varios bytes en un archivo mapeado ahora usa `find`. Un pie de Unreal inválido deja seguir al lector normal. Se probaron KPKA v4, Unreal v10 y v11, archivos divididos entre trabajadores y un falso positivo dentro de BAHS. Se conservaron la extracción de NDSR, el censo de variantes y el cálculo de claves. El traductor .NET 10 recompilado superó sus tres autopruebas. Con MAIN se compilaron 40 módulos DKSH de 40 y se identificaron 45 pares de entrada. Falta reconstruir el paquete completo con la RomFS privada para saber cuántos módulos adicionales aporta el nuevo extractor.

El servicio gráfico, la lectura de correcciones de buffers y la precarga usan archivos sin un segundo búfer de stdio. Se ejecutaron el lector enlazado y newlib con un archivo regular simulado y bloques de sistema de tamaño no especificado. Se verificaron los bytes de cada lectura y el rechazo de un índice al que le faltaba un byte.

| Ensayo sintético | Antes | Ahora |
| --- | ---: | ---: |
| Llamadas a lectura para cabecera e índice de 3.893 entradas | 3 | 2 |
| Llamadas a lectura para 100 entradas de 3.800 bytes en orden no secuencial | 299 | 100 |
| Bytes pedidos para esas 100 entradas | 430.864 | 380.000 |
| Llamadas para cabecera e índice de una entrada pequeña | 1 | 2 |

Las mediciones corresponden al límite de llamadas de newlib. La latencia en microSD y los FPS siguen sin medirse.

## Inicio, memoria y compatibilidad

El vigilante de arranque puede escribir el registro a los cinco segundos mientras el lanzador sigue vaciando el mismo anillo. Se reprodujo el acceso de un segundo consumidor con dos hilos de host. Ahora el segundo intento vuelve sin esperar y el dueño termina el vaciado. El cierre de emergencia evita cerrar un archivo en uso. Los indicadores de avance se publican con operaciones atómicas. La prueba verifica orden, contenido final y cero pérdidas en ese escenario. La protección de la pila de excepciones simultáneas del original es independiente y queda pendiente.

- **Afinidad.** El NPDM del fork conserva CPU 0 a 2 y 32 MiB de recursos de sistema. El de 0.1.5 permite CPU 3 y reserva 48 MiB. El original consulta el permiso efectivo para mover el servicio o los hilos fijados al núcleo 3. La cantidad de núcleos permitidos y la cuota de hilos son límites distintos. El fork mantiene las seis identidades lógicas, el reparto de trabajadores, las colas y las señales de terminación comprobadas. Sigue pendiente medir el pico real frente a los 96 hilos.
- **Compresión.** El almacén de 0.1.5 reserva 1 GiB de direcciones virtuales. Cada restauración debe publicar el bloque completo antes de que otro hilo lo lea. El propio `include/o2n/zram.h` describe una ventana de lecturas de cero y escrituras perdidas sin alias. Para habilitarlo habría que validar juntos el mapa del heap, la entrada de excepciones, las regiones usadas por llamadas al sistema y las páginas compartidas con la GPU. Se conservan la reserva virtual de 9.728 MiB, los bloques de 64 KiB y la reutilización de ventanas GPU de 256 KiB.
- **RomFS.** El original escribe un índice `O2NRPAK1` con partes numeradas. El fork consume una imagen RomFS estándar dividida en partes y valida su instalación. No se cambió el formato de la imagen ya preparada para MKW.
- **Parches por juego.** Las 27 líneas `patch =` de `games/bananza/patches` corresponden a 16 pares únicos de posición e instrucción original, incluidas las opciones. Al comparar en memoria los valores de 32 bits little endian del MAIN verificado de MKW, coincidieron 0 de 16. No se aplicaron esos parches, los reemplazos de shaders del otro título ni cambios de reloj.

## Reproducibilidad del runtime ARM64

Después de la [compilación de 4b456aa en Actions](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/50178921769), la comparación con un entorno local mostró que el orden de los objetos NVN dependía de la configuración regional. El orden de los miembros de la biblioteca de VP9 dependía del recorrido del sistema de archivos. Ambos cambiaban direcciones del ejecutable. Además, el enlazador incluye las rutas de depuración en el cálculo del identificador.

El Makefile ahora ordena cada grupo de fuentes y la lista de libvpx, reconstruye la biblioteca cuando cambian las reglas y normaliza los prefijos de depuración. Para comprobarlo se usaron dos árboles limpios en rutas diferentes con la misma cadena de herramientas, uno con `LC_ALL=C` y el otro con `LC_ALL=en_US.utf8` y el recorrido de libvpx invertido. Tanto `o2n-game.nso` como `o2n-game.npdm` coincidieron byte por byte. La [tabla del candidato](arranque-10-verificacion.md) identifica el NSO local. La comparación se limita a esos dos entornos. Para identificar la descarga de Actions hay que usar el manifiesto y el commit de su propio ZIP.

## Cómo repetir las comprobaciones

En un entorno con las dependencias del proyecto y `O2N_DEKO_INCLUDE` apuntando al directorio de `deko3d.h`, las siguientes pruebas públicas necesitan únicamente el código del fork. La compilación del traductor requiere .NET 10. Las pruebas del ELF usan Unicorn 2.1.4 y las herramientas de devkitA64 en PATH.

```sh
make check-public check-cave
./scripts/build-shader-tools.sh
dotnet external/xlate/o2n_xlate.dll selftest
python3 -m unittest discover -s tests/profile -p 'test_*.py'
python3 -m unittest discover -s tests/shaders -p 'test_*.py'
make -C app FRONT=game
python3 -I tests/cpu/verify_nvn.py build/o2n-game.elf
python3 -I tests/cpu/verify_vp9.py build/o2n-game.elf
```

Con `EXEFS` apuntando a los cinco módulos privados de la actualización 917504, el verificador comprueba las identidades y los segmentos antes de ejecutar los ensayos. Los archivos del juego permanecen fuera del repositorio.

```sh
python3 -I tests/profile/verify_mkw_deferred.py "$EXEFS"
python3 -I tests/profile/verify_mkw_menu.py "$EXEFS"
python3 -I tests/profile/verify_mkw_workers.py "$EXEFS" --stress
```

Pasaron 127 pruebas de perfil y 130 de shaders en el entorno local. El perfil generado conserva la huella SHA-256 `0149bae8254144cbad5db2dab4a016d7fc5d5eef496d4e62b7fc9ac61363a527`. El último registro físico sigue siendo el del noveno arranque. El primer fotograma real, la ejecución del juego completo y la estabilidad en consola requieren evidencia adicional.
