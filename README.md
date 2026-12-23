# Arduino Web IDE
Edit sketches in the browser and upload over USB to Arduino Uno/Nano (ATmega328P) or classic ESP32.

## Publish the page
Upload these files to a repository, then Settings → Pages → Deploy from a branch → main, / (root).

## Run the compile server (on your computer)
Install Python 3 and arduino-cli, then:

    arduino-cli core update-index
    arduino-cli core install arduino:avr

For ESP32:

    arduino-cli config init
    arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
    arduino-cli core update-index
    arduino-cli core install esp32:esp32

Start it with your Pages address (no repository name).

Windows PowerShell:

    $env:IDE_ORIGIN="https://yourname.github.io"; python server.py

Mac or Linux:

    IDE_ORIGIN=https://yourname.github.io python3 server.py

## Limits
- Use Chrome or Edge. iPhone and iPad can't upload.
- Android WebUSB supports CH340 boards only.
- A phone can't reach `localhost` on your PC. Open a .hex or merged .bin, or host the server with HTTPS.
- Don't expose the server publicly without a password and usage limits.
