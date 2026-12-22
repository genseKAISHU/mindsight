// 逐份读取，某份经历失败时保留其他已获取的资料。
export async function loadMaterials(list, getDetail) {
  const results = await Promise.allSettled(list.map(item => getDetail(item.id)))
  const entries = []
  const failed = []
  for (const [index, result] of results.entries()) {
    if (result.status === 'rejected') {
      failed.push(list[index].title)
      continue
    }
    const archive = result.value.data
    entries.push(...archive.entries.map(entry => ({
      ...entry, portfolioId: archive.id, portfolioTitle: archive.title
    })))
  }
  return { entries, failed }
}
