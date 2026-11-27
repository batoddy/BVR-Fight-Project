#include <exception>
#include <iostream>
#include <string>

#include "control/sim.hpp"
#include "io/connection.hpp"
#include "control/operator/operator_pilot.hpp"   // operatör kontrolü

int main(int argc, char* argv[])   // kullanım: main.exe [--operator red] [IPv4] [port]; varsayılan scenario.yaml connection
{
    try
    {
        const OperatorArguments arguments(argc, argv);   // operatör kontrolü: --operator red ayıklanır, kalanlar host ve port
        const std::string host = arguments.positional.size() > 0 ? arguments.positional[0] : "127.0.0.1";
        const int port = arguments.positional.size() > 1 ? std::stoi(arguments.positional[1]) : 6000;

        Connection connection(host, static_cast<unsigned short>(port));
        Sim sim;
        sim.start(connection.receive_hello());   // uçaklar ve füze slotları

        sim.set_hostile_by_operator(arguments.is_hostile_by_operator);   // operatör kontrolü
        if (arguments.is_hostile_by_operator)
        {
            std::cout << "red operatorde (FSM yerine OperatorPilot)\n";
        }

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
