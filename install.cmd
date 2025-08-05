echo Installing sabd..
echo Virtual environment .venv not found.
echo Creating virtual environment .venv
py -m venv .venv
call .venv\Scripts\activate
python -m ensurepip --upgrade
python -m pip install --upgrade pip
python -m pip install poetry
python -m poetry install
echo End of the installation.
pause
