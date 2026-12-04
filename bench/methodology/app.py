from dedupe.core import make_names, find_pairs

def main():
    names = make_names(700, 42)
    pairs = find_pairs(names, 2)
    print(f"pairs={len(pairs)}")

if __name__ == '__main__':
    main()
