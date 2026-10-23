"""Inspect and query a local source library using only Python's standard library."""

import argparse
import json
from pathlib import Path
import sqlite3
from .library import Library,read_json


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--library',type=Path,required=True)
    commands=parser.add_subparsers(dest='action',required=True);commands.add_parser('contents')
    search=commands.add_parser('search');search.add_argument('query');search.add_argument('--mode',choices=['terms','literal'],default='terms')
    for field in ['book-id','chapter-id','subject','edition']:search.add_argument('--'+field)
    search.add_argument('--class-level',type=int);search.add_argument('--limit',type=int,default=5)
    resolve=commands.add_parser('resolve');resolve.add_argument('citation',type=Path)
    unit=commands.add_parser('unit');unit.add_argument('unit_key')
    span=commands.add_parser('span');span.add_argument('span_id')
    block=commands.add_parser('block');block.add_argument('block_id')
    bookmark=commands.add_parser('bookmark');bookmark.add_argument('bookmark',type=Path)
    args=parser.parse_args()
    try:
        library=Library(args.library)
        if args.action=='contents':result=library.contents()
        elif args.action=='resolve':result=library.resolve_citation(read_json(args.citation,4096))
        elif args.action=='unit':result=library.read_unit(args.unit_key)
        elif args.action=='span':result=library.read_span(args.span_id)
        elif args.action=='block':result=library.read_block(args.block_id)
        elif args.action=='bookmark':result=library.resolve_bookmark(read_json(args.bookmark,4096))
        else:result=library.search(args.query,mode=args.mode,book_id=args.book_id,chapter_id=args.chapter_id,subject=args.subject,
                                   class_level=args.class_level,edition=args.edition,limit=args.limit)
        print(json.dumps(result,ensure_ascii=True))
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as error:parser.exit(2,f'Source lookup failed: {error}\n')


if __name__=='__main__':main()
