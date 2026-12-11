#include <exception>
#include <iostream>
#include <string>
#include <vector>

#include "control/sim.hpp"
#include "io/connection.hpp"

// kullanım: main.exe [--aircraft <id>] [IPv4] [port]
//   --aircraft: yönetilecek uçak (senaryodaki id, ör. blue); verilmezse sim'in boşta bıraktığı ilk uçak.
//   İki uçağı da C++ uçursun: iki süreç (--aircraft blue ve --aircraft red) aynı sime bağlanır.
int main(int argc, char* argv[])
{
    try
    {
        std::string aircraft_id;
        std::vector<std::string> positional;
        for (int index = 1; index < argc; ++index)
        {
            const std::string argument = argv[index];
            if (argument == "--aircraft" && index + 1 < argc)
            {
                aircraft_id = argv[index + 1];
                index += 1;
            }
            else
            {
                positional.push_back(argument);
            }
        }
        const std::string host = positional.size() > 0 ? positional[0] : "127.0.0.1";
        const int port = positional.size() > 1 ? std::stoi(positional[1]) : 6000;

        Connection connection(host, static_cast<unsigned short>(port));
        Sim sim;
        connection.send_hello_ack(sim.start(connection.receive_hello(), aircraft_id));   // uçaklar, füze slotları; yönettiğim uçak

        Message state;
        while (connection.receive(state))        // Python "end" gönderince false
        {
            connection.send(sim.step(state));
        }
    }
    catch (const std::exception& error)
    {
        std::cerr << "Hata: " << error.what() << '\n';
        return 1;
    }
    return 0;
}
