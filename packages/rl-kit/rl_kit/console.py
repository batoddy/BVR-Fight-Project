"""Terminal çıktısının dosyaya kopyası (deneyin konsol kaydı)."""


class ConsoleTee:
    """Terminale yazılanı bir dosyaya da yazar. Her yazışta diske aktarır: eğitim yarıda kesilse de o ana kadarki kayıt kalır.
    Hata mesajları (stderr) da aynı dosyaya gider: çöken eğitimin sebebi kayıtta görünür."""

    def __init__(self, stream, file):
        self.stream = stream
        self.file = file

    def write(self, text):
        self.stream.write(text)
        self.file.write(text)
        self.file.flush()
        return len(text)

    def flush(self):
        self.stream.flush()
        self.file.flush()

    # Diğer özellikler (encoding, isatty...) asıl akıştan okunur.
    def __getattr__(self, name):
        return getattr(self.stream, name)
