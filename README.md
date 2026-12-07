# Home Assistant Napper

Integración de solo lectura para Home Assistant. Muestra la próxima siesta prevista por Napper y el tiempo transcurrido desde que la bebé se durmió o despertó.

La integración está escrita en Python y el panel usa YAML y tarjetas nativas de Home Assistant. El proyecto incluye traducciones en español e inglés.

## Instalación

Requiere Home Assistant Core **2026.10.4 o posterior**. Home Assistant incluye el entorno de Python que usa la integración.

1. Descomprime el archivo y copia la carpeta `custom_components/home_assistant_napper/` al directorio `custom_components/` de tu configuración. El archivo `manifest.json` debe quedar en `<config>/custom_components/home_assistant_napper/manifest.json`.
2. Reinicia Home Assistant.
3. Abre **Ajustes → Dispositivos y servicios → Añadir integración** y busca **Home Assistant Napper**.
4. Ingresa tu correo de Napper y el código de un solo uso que recibas. Si la cuenta tiene varios perfiles, selecciona el que quieras mostrar.

Si ya instalaste el ZIP anterior, Home Assistant registra este paquete como una integración nueva. Revisa las entidades y automatizaciones vinculadas antes de retirar la instalación anterior.

La consulta se realiza cada 60 segundos de forma predeterminada. Puedes ajustar el intervalo en **Configurar** dentro de la integración.

## Panel familiar

Abre los dispositivos de Home Assistant Napper y anota los identificadores reales de las cuatro entidades. El nombre del perfil y el idioma de Home Assistant determinan esos identificadores.

| Nombre del sensor | Identificador de ejemplo |
| --- | --- |
| Tiempo dormida | `sensor.bebe_tiempo_dormida` |
| Tiempo despierta | `sensor.bebe_tiempo_despierta` |
| Próxima siesta | `sensor.bebe_proxima_siesta` |
| Duración prevista de la siesta | `sensor.bebe_duracion_prevista_de_la_siesta` |

Crea un panel vacío en **Ajustes → Paneles**. Abre el panel, entra a editarlo y usa **Editor de configuración sin procesar**. Pega el contenido de [dashboard/home-assistant-napper.yaml](dashboard/home-assistant-napper.yaml) en ese panel y cambia los cuatro identificadores de ejemplo por los tuyos antes de guardar.

## Cómo se calculan los tiempos

- **Próxima siesta.** Se muestra la primera predicción futura que devuelve Napper y su duración cuando está disponible.
- **Dormida.** En la siesta se resta el tiempo de las pausas registradas. De noche se usa la hora de acostarse registrada o el fin de un despertar nocturno, según el evento más reciente. La hora de acostarse es una aproximación al inicio del sueño.
- **Despierta.** El contador parte del último despertar, del cierre de la siesta o del inicio de una pausa o despertar nocturno activo, según el registro disponible.
- Cuando Napper no ofrece un horario, queda sin dato y los contadores siguen funcionando. Cuando faltan los registros necesarios para un contador, el panel muestra **Tiempo sin datos**. Esto también puede ocurrir al cambiar el día si Napper omite los registros de la noche anterior.

La integración usa la API privada de Napper. La disponibilidad real de las predicciones debe confirmarse con tu cuenta. Los datos se muestran según lo registrado en Napper y pueden aparecer en la siguiente consulta.

## Privacidad

Se consulta la actividad de sueño del perfil elegido. Los registros familiares, el código de acceso y los tokens se excluyen de los mensajes de depuración de la integración. Home Assistant guarda el correo y los tokens en su configuración, así que trata sus copias de seguridad como datos privados.

## Desarrollo

Usa Python 3.14. Las pruebas simulan la API de Napper con perfiles y horarios ficticios.

```sh
python -m pip install -r requirements-test.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
```

La integración se basa en [g-nogueira/home-assistant-napper](https://github.com/g-nogueira/home-assistant-napper) v0.1.1. El manejo del horario toma como referencia [bbruenings/ha-napper](https://github.com/bbruenings/ha-napper) v0.2.0. Los avisos MIT de ambos proyectos están en [LICENSE](LICENSE).
