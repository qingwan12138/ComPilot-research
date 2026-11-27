#!/bin/bash
exec apt-get -o Dir::Etc::sourcelist="$PWD/dependencies/apt/sources.list" -o Dir::Etc::sourceparts=- -o Dir::State::Lists="$PWD/dependencies/apt/lists" -o Acquire::Languages=none "$@"
