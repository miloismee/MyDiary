cmake_minimum_required(VERSION 3.21)
project(MyDiary VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 REQUIRED COMPONENTS Widgets Gui Core Network Xml)

find_library(SQLITE3_LIBRARY sqlite3 REQUIRED)
find_library(CRYPTO_LIBRARY crypto REQUIRED)
find_library(Z_LIBRARY z REQUIRED)

add_executable(MyDiary WIN32 main.cpp ui.cpp app.h)
target_link_libraries(MyDiary PRIVATE
    Qt6::Widgets Qt6::Gui Qt6::Core Qt6::Network Qt6::Xml
    ${SQLITE3_LIBRARY} ${CRYPTO_LIBRARY} ${Z_LIBRARY}
)

add_executable(import_word WIN32 import_word.cpp main.cpp ui.cpp app.h)
target_compile_definitions(import_word PRIVATE MYDIARY_IMPORT_WORD_NO_MAIN)
target_link_libraries(import_word PRIVATE
    Qt6::Widgets Qt6::Gui Qt6::Core Qt6::Network Qt6::Xml
    ${SQLITE3_LIBRARY} ${CRYPTO_LIBRARY} ${Z_LIBRARY}
)
