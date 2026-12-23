"""Run typed models through the operator's registered SimInTech MCP."""
import argparse
import asyncio
import base64
import hashlib
import json
from pathlib import Path
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from build import ROOT


async def run(args):
    with args.config.open('rb') as stream:
        registration = tomllib.load(stream)['mcp_servers']['simintech']
    transport = StdioServerParameters(command=registration['command'], args=registration['args'])
    async with stdio_client(transport) as (reader,writer), ClientSession(reader,writer) as client:
        await client.initialize()
        async def call(name, **values):
            result = await asyncio.wait_for(client.call_tool(name,values),args.timeout)
            if result.isError:
                raise RuntimeError(f'{name}: {result.content[0].text}')
            return json.loads(result.content[0].text)

        catalog=await call('block_catalog')
        for spec_path in sorted((ROOT/'scripts'/'mcp_models').glob('*.json')):
            plan=json.loads(spec_path.read_text())
            model=plan['model']
            for block in model['blocks']:
                fields=catalog[block['class_name']]
                allowed=set(fields['numeric']) | set(fields['integer']) | set(fields['enum'])
                if set(block['props'])-allowed:
                    raise ValueError(f'Unsupported properties: {block}')
            print(spec_path.stem,flush=True)
            await call('create_project',template='empty')
            await call('build_model',model=model)
            saved=await call('save_project',format='xprt')
            await call('open_project',project_id=saved['project_id'])
            actual=await call('inspect_model')
            run=await call('simulate',experiment=plan['experiment'])
            folder=args.destination/spec_path.stem/run['run_id']
            folder.mkdir(parents=True,exist_ok=False)
            (folder/'inspect.json').write_text(json.dumps(actual,ensure_ascii=False))
            (folder/'run.json').write_text(json.dumps(run,ensure_ascii=False,indent=2))
            issues=[]
            for name,meta in run['artifacts'].items():
                if Path(name).name!=name:
                    raise ValueError('Unexpected artifact name')
                try:
                    export=await call('read_artifact',run_id=run['run_id'],name=name)
                except RuntimeError as err:
                    issues.append({'file':name,'error':str(err)})
                    continue
                data=base64.b64decode(export['base64'],validate=True)
                if len(data)!=meta['bytes'] or hashlib.sha256(data).hexdigest()!=meta['sha256']:
                    raise ValueError(f'Artifact integrity: {name}')
                (folder/name).write_bytes(data)
            if issues:
                (folder/'export_issues.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2))
                print(f'Incomplete retrieval: {folder}',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--config',type=Path,default=Path.home()/'.codex/config.toml')
    parser.add_argument('--timeout',type=int,default=240)
    asyncio.run(run(parser.parse_args()))
