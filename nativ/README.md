# nativ — crate-ul Rust

Schelet gol. Se creează la faza 5, după profil.

Reguli care se aplică din prima linie:
- un singur apel JNI per tick per kernel (nu per entitate, nu per bloc)
- date împachetate în direct ByteBuffer, refolosit între tick-uri
- `catch_unwind` pe fiecare funcție exportată, coduri de eroare în loc de panic
- zero alocare în buclele fierbinți
- nicio mutare de lume din cod nativ
- rezultate deterministe
