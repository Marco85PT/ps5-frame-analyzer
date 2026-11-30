# PS5 Frame Analyzer

Analizzatore live modulare per Windows 11. Permette di scegliere la finestra visibile di Chiaki-ng, acquisirla con Windows Graphics Capture e mostrare una stima in tempo reale dei fotogrammi visivamente distinti, oltre a statistiche di sessione, frame time, ripetizioni e possibili stutter. Le misure si riferiscono all'immagine visualizzata e acquisita sul PC; non leggono gli FPS interni della PS5.

## Avvio

Richiede Windows 11 x64 e Python 3.12. Da PowerShell:

```powershell
cd C:\tmp\ps5-frame-analyzer
Set-ExecutionPolicy -Scope Process Bypass
.\run.ps1
```

Lo script prepara `.venv`, installa le dipendenze e avvia la GUI. Aprire prima Chiaki-ng e connettersi alla console, poi aggiornare l'elenco e selezionare la sua finestra. Il log di debug viene scritto in `ps5-frame-analyzer.log`.

## Creare l'eseguibile Windows

Con Python 3.12 e le dipendenze installate, eseguire in PowerShell:

```powershell
cd C:\tmp\ps5-frame-analyzer
.\build-exe.ps1
```

L'eseguibile viene creato in `dist\PS5FrameAnalyzer\PS5FrameAnalyzer.exe`. Conservare l'intera cartella `dist\PS5FrameAnalyzer`: contiene anche librerie e file Qt necessari. Si può avviare l'EXE con doppio clic o creare un collegamento sul desktop. La build richiede Internet la prima volta per installare PyInstaller.

## Architettura

- `windows.py`: enumera le finestre top-level visibili con Win32.
- `capture.py`: backend Windows Graphics Capture, in un thread dedicato; analizza ogni frame nella callback e limita la frequenza degli aggiornamenti di anteprima.
- `analysis.py`: ritaglia la zona centrale, riduce il campionamento, calcola una luminanza e distingue cambiamenti visivi da variazioni piccole. Calcola cadenza live, frame time, 1% low, ripetizioni e stutter stimati.
- `ui.py`: dashboard PySide6, selettore, preview, regolazione sensibilità e grafici live.

## Scelta della cattura

Windows Graphics Capture (WGC) è la scelta del prototipo perché l'API Microsoft supporta direttamente un elemento di tipo finestra e consegna i fotogrammi tramite un frame pool Direct3D. La libreria `windows-capture` fornisce un wrapper Python aggiornato per WGC e consente di selezionare una finestra tramite titolo. Il feed degli eventi può essere guidato dalle modifiche e `minimum_update_interval` limita la frequenza senza garantirla: gli istanti osservati non vanno interpretati come intervalli certi di rendering del gioco.

La Desktop Duplication API (DXGI) rimane un'alternativa per catturare un monitor intero. Da sola non individua il contenuto isolato di una finestra; richiederebbe catturare il desktop e ritagliare la posizione della finestra, con possibili errori quando si sposta o cambia dimensione. `PrintWindow`/GDI sono più semplici ma non sono una base affidabile per contenuti accelerati via GPU. La resa specifica di Chiaki-ng va comunque verificata sul PC di destinazione: finestre minimizzate, protette o con superfici non condivisibili possono restituire frame vuoti o interrompere la cattura.

## Limiti attuali

La stima usa la luminanza su una griglia ridotta della regione centrale. Un campione è considerato cambiato se almeno l'1,2% dei punti cambia oltre la soglia del filtro rumore (predefinita 12/16) e la differenza media supera 1,5 livelli. Aumentare il filtro può ridurre falsi cambi dovuti alla compressione, ma rischia di scartare movimenti sottili. Il frame time è il tempo tra cambiamenti rilevati; gli stutter sono intervalli oltre 1,5 volte la mediana oppure 8 ms sopra la mediana. Il filtro è regolabile dalla GUI.

Sono euristiche per il flusso visualizzato: compressione video, scene quasi statiche, HUD, animazioni, refresh dello schermo, compositor di Windows, ritardi o frame persi in acquisizione possono alterare il risultato. I fotogrammi ripetuti contano i callback di acquisizione senza un cambiamento rilevato e non equivalgono ai frame interni ripetuti dal motore. Un gioco statico può mostrare 0 FPS visivi anche se continua a renderizzare. I percentili 1%/0.1% sono stime sui tempi tra cambiamenti visivi. L'app deve essere provata con Chiaki-ng e va interpretata come strumento comparativo di fluidità, non come telemetria certificata della console.

## Prossimi incrementi

1. Provare compatibilità e comportamento della finestra Chiaki-ng su Windows 11, inclusi ridimensionamento, occlusione e minimizzazione.
2. Confrontare le stime con clip a cadenza nota e regolare le soglie per differenti bitrate e scene.
3. Aggiungere session recording, export CSV/JSON e report grafici.

