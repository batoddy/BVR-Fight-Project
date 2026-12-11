#pragma once

#include "io/messages.hpp"
#include "model/world.hpp"

// C++ hesapları -> command mesajında fighter'ın "annotations" alanı (kanal değerleri) ve hello_ack'teki kanal bildirimi.
// Python bunları uygulamaz; yalnız kayda (annotations/<uçak>.csv) yazar, görüntüleyici gösterir.
// Zaman damgasını Python koyar: hesap, gönderdiği state'in zamanına aittir.
class CalculationWriter
{
public:
    static Json write(const World& world);                             // fighter'ın düşmana göre kanal değerleri {anahtar: değer}
    static Json channels();                                            // kanal bildirimi: anahtar, tür, birim, etiket, grup (bvr-protocol kanal şeması)

private:
    static Json to_json(const Aircraft& own, const Aircraft& enemy);   // bir uçağın karşı uçağa göre hesapları ve çizim sabitleri
};
