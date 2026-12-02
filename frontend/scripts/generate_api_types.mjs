import fs from 'node:fs'
import path from 'node:path'

const root = path.resolve(import.meta.dirname, '..')
const openapiPath = path.resolve(root, '../packages/contracts/openapi.json')
const outPath = path.resolve(root, 'src/api/schema.d.ts')

const spec = JSON.parse(fs.readFileSync(openapiPath, 'utf8'))

function schemaToTs(schema, indent = 0) {
  if (!schema) return 'unknown'
  if (schema.$ref) {
    const name = schema.$ref.split('/').pop()
    return `components['schemas']['${name}']`
  }
  if (schema.enum) {
    return schema.enum.map((v) => JSON.stringify(v)).join(' | ')
  }
  if (schema.anyOf) {
    return schema.anyOf.map((s) => schemaToTs(s, indent)).join(' | ')
  }
  if (schema.oneOf) {
    return schema.oneOf.map((s) => schemaToTs(s, indent)).join(' | ')
  }
  if (schema.allOf) {
    return schema.allOf.map((s) => schemaToTs(s, indent)).join(' & ')
  }
  switch (schema.type) {
    case 'string':
      return 'string'
    case 'integer':
    case 'number':
      return 'number'
    case 'boolean':
      return 'boolean'
    case 'null':
      return 'null'
    case 'array':
      return `(${schemaToTs(schema.items, indent)})[]`
    case 'object': {
      const props = schema.properties || {}
      const keys = Object.keys(props)
      if (keys.length === 0) {
        return 'Record<string, unknown>'
      }
      const req = new Set(schema.required || [])
      const pad = '  '.repeat(indent + 1)
      const endPad = '  '.repeat(indent)
      const lines = keys.map((k) => {
        const opt = req.has(k) ? '' : '?'
        return `${pad}'${k}'${opt}: ${schemaToTs(props[k], indent + 1)}`
      })
      return `{\n${lines.join('\n')}\n${endPad}}`
    }
    default:
      return 'unknown'
  }
}

const schemas = spec.components?.schemas || {}
const schemaLines = Object.keys(schemas)
  .sort()
  .map((name) => `    '${name}': ${schemaToTs(schemas[name], 2)}`)

const pathsObj = spec.paths || {}
const pathLines = Object.keys(pathsObj)
  .sort()
  .map((p) => {
    const methods = Object.keys(pathsObj[p])
      .filter((m) => ['get', 'post', 'put', 'patch', 'delete'].includes(m))
      .map((m) => {
        const op = pathsObj[p][m]
        const resp200 =
          op.responses?.['200']?.content?.['application/json']?.schema ??
          op.responses?.['201']?.content?.['application/json']?.schema ??
          op.responses?.['202']?.content?.['application/json']?.schema
        const respType = resp200 ? schemaToTs(resp200, 4) : 'unknown'
        return `      ${m}: {\n        responses: {\n          200: { content: { 'application/json': ${respType} } }\n        }\n      }`
      })
    return `  '${p}': {\n${methods.join('\n')}\n  }`
  })

const content = `/* Generated from packages/contracts/openapi.json via scripts/generate_api_types.mjs */\n\nexport interface paths {\n${pathLines.join('\n')}\n}\n\nexport interface components {\n  schemas: {\n${schemaLines.join('\n')}\n  }\n}\n`

fs.writeFileSync(outPath, content, 'utf8')
console.log(`Wrote ${outPath} (${Object.keys(pathsObj).length} paths, ${Object.keys(schemas).length} schemas)`)
