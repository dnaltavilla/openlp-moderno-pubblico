"""
Write the lists of the documentation which come from the code: the addresses of the server for the devices (api.md),
and the checks which use the real program (checks.md).

    python scripts/make_docs.py <folder of the documentation>
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V2 = 'openlp/core/api/versions/v2/'
# The file, the start of its addresses and the title
SERVER = (
    ('openlp/core/api/main.py', '', 'Pages and files'),
    (V2 + 'core.py', '/api/v2/core', 'Access, devices and the system'),
    (V2 + 'controller.py', '/api/v2/controller', 'Live'),
    (V2 + 'service.py', '/api/v2/service', 'Service'),
    (V2 + 'plugins.py', '/api/v2/plugins', 'Search and send'),
    (V2 + 'songs.py', '/api/v2/songs', 'Songs'),
    (V2 + 'presenter.py', '/api/v2/presenter', 'Presentations and sharing from a device'),
    ('openlp/core/ui/media/remote.py', '/api/v2/media', 'Audio and video'))
API = """# Server for the devices

This list is made from the code by `scripts/make_docs.py`. How a request is answered, and which data it takes, is in the file named under each title.

- **Address:** `http://<computer>:4316`. The port can be changed in the settings.
- **Changes of the live:** they arrive through a WebSocket on port 4317, as JSON. Its fields are in `openlp/core/api/websocketspoll.py`.
- **Access:** send the token of `POST /api/v2/core/login` in the header `Authorization`.
  - *no*: everybody on the local network can use it.
  - *yes*: a login is needed, unless the user switched the access off in the settings.
  - *always*: a login is needed, also when the access is switched off.
"""  # noqa: E501
CHECKS = """# Checks which use the real program

This list is made from the scripts in `scripts/e2e` by `scripts/make_docs.py`. Each of them starts OpenLP with data which is thrown away afterwards. `<repo>` is the folder of the code; what is in square brackets can be left out. How to run them is in [CONTRIBUTING.md](../CONTRIBUTING.md).

"""  # noqa: E501


def read(path):
    return ast.parse(path.read_text(encoding='utf-8'))


def get_text(node):
    """
    The first paragraph of the description, in one line which fits into a table
    """
    text = (ast.get_docstring(node) or '').split('\n\n')[0]
    return ' '.join(text.split()).replace('|', '\\|').replace('<', '&lt;')


def get_routes(tree):
    """
    Every address: the method, the address, who can use it and what it does
    """
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef):
            continue
        names = {node.id for node in function.decorator_list if isinstance(node, ast.Name)}
        access = 'yes' if 'login_required' in names else 'always' if names else 'no'
        text = get_text(function) or function.name.replace('_', ' ').capitalize()
        for node in function.decorator_list:
            if isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'route':
                methods = [ast.literal_eval(keyword.value) for keyword in node.keywords if keyword.arg == 'methods']
                yield ', '.join(methods[0]) if methods else 'GET', node.args[0].value, access, text


def main():
    folder = Path(sys.argv[1])
    parts = [API]
    for name, prefix, title in SERVER:
        routes = sorted(get_routes(read(ROOT / name)), key=lambda route: (route[1], route[0]))
        parts.append(f'\n## {title}\n\n`{name}`\n\n| Method | Address | Access | What it does |\n|---|---|---|---|\n')
        parts += [f'| {method} | `{prefix}{address}` | {access} | {text} |\n'
                  for method, address, access, text in routes]
    (folder / 'api.md').write_text(''.join(parts), encoding='utf-8', newline='\n')
    parts = [CHECKS, '| Script | What it checks |\n|---|---|\n']
    for path in sorted((ROOT / 'scripts' / 'e2e').glob('*.py')):
        parts.append(f'| `{path.name}` | {get_text(read(path))} |\n')
    (folder / 'checks.md').write_text(''.join(parts), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
