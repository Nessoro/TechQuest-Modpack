#!/usr/bin/env python3
"""Print Chunky commands for a bounded transport corridor in block coordinates."""

import argparse
import re


def corridor(x1, z1, x2, z2, view_distance):
    # Include the observed view distance and two chunks beyond it.
    padding = view_distance + 2
    left = min(x1, x2) // 16 - padding
    right = max(x1, x2) // 16 + padding
    top = min(z1, z2) // 16 - padding
    bottom = max(z1, z2) // 16 + padding
    # Chunky uses an inclusive selection. Both ends are chunk-aligned.
    count = (right - left + 1) * (bottom - top + 1)
    return (16 * left, 16 * top, 16 * right, 16 * bottom), count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for coordinate in ('x1', 'z1', 'x2', 'z2'):
        parser.add_argument(coordinate, type=int)
    parser.add_argument('--view-distance', type=int, required=True)
    parser.add_argument('--world', default='minecraft:overworld')
    parser.add_argument('--max-chunks', type=int, default=10_000)
    args = parser.parse_args()
    if not 2 <= args.view_distance <= 32:
        parser.error('view distance must be in the server range 2–32')
    if not re.fullmatch(r'[a-z0-9_.-]+:[a-z0-9_./-]+', args.world):
        parser.error('enter the dimension identifier shown by Chunky')
    if args.max_chunks < 1:
        parser.error('max-chunks must be positive')
    corners, count = corridor(args.x1, args.z1, args.x2, args.z2, args.view_distance)
    if any(abs(coordinate) >= 29_999_984 for coordinate in corners):
        parser.error('selection exceeds the Minecraft coordinate limit')
    if count > args.max_chunks:
        parser.error(f'selection covers {count:,} chunks, above the {args.max_chunks:,} chunk limit')
    print(f'# {count:,} selected chunks. Review the selection with the server empty.')
    print(f'chunky world {args.world}')
    print('chunky shape rectangle')
    print('chunky corners ' + ' '.join(map(str, corners)))
    print('chunky selection')
    print('# Start separately after checking the world, bounds and available disk space.')
    print('# chunky start')


if __name__ == '__main__':
    main()
