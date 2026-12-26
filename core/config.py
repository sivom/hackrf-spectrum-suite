SAFE_AMP = "0"  # Enforces bypassed U13 RF amp (-a 0) for your board

BAND_PRESETS = {
    "FM Broadcast (NYC/NJ) [88-108 MHz]": ("88", "108", "50000"),
    "Civil Airband (TEB/EWR) [118-137 MHz]": ("118", "137", "25000"),
    "NOAA Weather & Marine [156-163 MHz]": ("156", "163", "25000"),
    "ISM / Keyfobs / Sensors [310-440 MHz]": ("310", "440", "50000"),
    "UHF GMRS / Public Safety [450-470 MHz]": ("450", "470", "25000"),
    "ISM / LoRa / Meters [902-928 MHz]": ("902", "928", "100000"),
    "Aircraft ADS-B [1088-1092 MHz]": ("1088", "1092", "500000"),
    "2.4 GHz Wi-Fi / ISM [2400-2485 MHz]": ("2400", "2485", "1000000"),
    "5.8 GHz Wi-Fi / FPV [5725-5875 MHz]": ("5725", "5875", "1000000"),
}
