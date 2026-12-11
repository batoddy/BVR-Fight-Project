#pragma once

#include <memory>
#include <string>

#include "io/messages.hpp"

// Uygulama yalnızca mesaj alır/verir; taşıma ayrıntıları .cpp içinde kalır.
class Connection
{
public:
    Connection(const std::string& host, unsigned short port);   // Python sunucusuna bağlanır (main.cpp adresi komut satırından okur)
    ~Connection();

    Connection(const Connection&) = delete;                      // kopyalanamaz: tek bir TCP bağlantısı
    Connection& operator=(const Connection&) = delete;

    Message receive_hello();                                     // ilk mesaj: hello; değilse hata
    void send_hello_ack(const Message& message);                 // hello'dan sonra, ilk state'ten önce bir kez (protokol v3)
    bool receive(Message& message);                              // ölçüm al; uçuş bittiyse ("end") false
    void send(const Message& message);                           // mesajı Python'a gönder

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
