import argparse
import sys

import auth
from proxy import Proxy
from resolver_config import parse_hostport, system_resolver

USAGE = "main.py <port> [dns_ip:port] [--auth USER:PASSWORD ...] [--auth-file FILE]"


def build_parser():
    p = argparse.ArgumentParser(prog="main.py", usage=USAGE, add_help=True)
    p.add_argument("port")
    p.add_argument("dns", nargs="?")
    p.add_argument("--auth", action="append", default=[], metavar="USER:PASSWORD",
                   help="включить USERNAME/PASSWORD (можно несколько раз)")
    p.add_argument("--auth-file", metavar="FILE",
                   help="файл с парами USER:PASSWORD, по одной в строке (пароль не виден в списке процессов)")
    return p


def main():
    args = build_parser().parse_args()  
    try:
        port = int(args.port)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print("Некорректный порт", file=sys.stderr)
        return 2
    if args.dns is not None:
        try:
            resolver = parse_hostport(args.dns)
        except ValueError:
            print("DNS-резолвер должен быть в формате IPv4:port", file=sys.stderr)
            return 2
    else:
        try:
            resolver = system_resolver()
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 2

    credentials = None
    if args.auth or args.auth_file:
        try:
            pairs = [auth.parse_pair(a) for a in args.auth]
            if args.auth_file:
                pairs += auth.load_file(args.auth_file)
            credentials = auth.Credentials(pairs)
        except (ValueError, OSError) as e:
            print(f"Ошибка учётных данных: {e}", file=sys.stderr)
            return 2

    proxy = Proxy(port, resolver, credentials)
    mode = f"USERNAME/PASSWORD ({len(credentials)} польз.)" if credentials else "отключена"
    print(f"SOCKS5-прокси слушает порт {port}, DNS: {resolver[0]}:{resolver[1]}, аутентификация: {mode}",
          file=sys.stderr)
    try:
        proxy.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
