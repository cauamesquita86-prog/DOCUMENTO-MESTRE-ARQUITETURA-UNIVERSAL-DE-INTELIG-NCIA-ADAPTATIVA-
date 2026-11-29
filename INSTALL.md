# Instalação

**Idioma:** [English](docs/en/INSTALL.md) · Português (Brasil)

Passo a passo por sistema operacional (Linux, macOS, Windows, sem Git): [docs/INSTALACAO.md](docs/INSTALACAO.md).

## Jeito mais simples

Baixe o projeto (botão **Code → Download ZIP** no GitHub, ou `git clone`), entre na pasta e rode:

* **Windows:** clique duas vezes em `scripts\start\maestro.bat`
* **Linux/macOS:** `sh scripts/start/maestro.sh`

Na primeira vez ele cria um ambiente isolado (`.venv`), instala, confere o ambiente e abre o navegador em
`http://127.0.0.1:8100/`. Nas próximas, só abre. Requer Python 3.10+ instalado. A interface abre em português ou em
inglês conforme o navegador; troque quando quiser pelo seletor no topo.

## Do GitHub, em 4 comandos

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python -m venv .venv && . .venv/bin/activate        # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -e ".[platform]"
python -m maestro doctor                            # confere o ambiente
maestro-platform --open                             # ou: python -m maestro platform
```

Requisitos: Python 3.10+ (testado na CI em Linux, Windows e macOS com 3.10–3.13).

| Uso | Comando |
|---|---|
| Só o núcleo/biblioteca e a vitrine | `pip install -e .` (nenhuma dependência externa) |
| Plataforma multimodelo | `pip install -e ".[platform]"` (acrescenta `cryptography`) |
| Desenvolvimento e testes | `pip install -e ".[dev]"` |
| Testes de navegador | `pip install -e ".[dev,e2e]" && python -m playwright install chromium` |
| Contêiner (vitrine) | `docker build -t maestro-vitrine .` |

## Onde ficam os dados

`~/.maestro-platform/` (mude com `--data`): `platform.sqlite3` (contas, chaves **cifradas**, histórico) e
`master.key` (chave mestra, permissão 0600). **Sem a chave mestra as chaves de API não podem ser decifradas.**

## Atualizar

```bash
python -m maestro platform-admin backup --dest ~/maestro-backup.sqlite3   # antes de atualizar
git pull && pip install -e ".[platform]"
python -m maestro platform                                                 # o esquema do banco migra sozinho
```

## Backup, restauração, senha

```bash
python -m maestro platform-admin backup  --dest arquivo.sqlite3   # cópia consistente (guarde master.key à parte)
python -m maestro platform-admin restore --src  arquivo.sqlite3   # com a plataforma PARADA; o banco atual é preservado
python -m maestro platform-admin reset-password --email voce@exemplo.com   # recuperação local (não há e-mail)
python -m maestro platform-admin check                             # integridade do banco e da chave mestra
```

## Desinstalar

```bash
pip uninstall maestro-adaptativo
rm -rf ~/.maestro-platform     # APAGA contas, chaves cifradas e histórico — faça backup antes, se quiser guardar
```
