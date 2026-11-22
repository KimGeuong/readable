// 데이터 불러오기 공통 훅 (훅: use로 시작하는, 여러 화면이 같이 쓰는 React 기능 묶음)
//
// 상태는 항상 셋 중 하나:
//   loading → 기다리는 중
//   success → 데이터 도착 (data)
//   error   → 실패 (error)
// retry()를 부르면 loading으로 돌아가 다시 요청한다.
//
// 사용법: load 함수는 useCallback 으로 감싸서 넘긴다.
//   const load = useCallback(() => recommend(request), [request])
//   const { state, retry } = useApi(load)
//   → request 가 바뀔 때만 load 가 새로 만들어지고, 그때만 다시 요청한다.
import { useEffect, useState } from 'react'

export type LoadState<T> =
  | { status: 'loading' }
  | { status: 'success'; data: T }
  | { status: 'error'; error: unknown }

export function useApi<T>(load: () => Promise<T>) {
  const [state, setState] = useState<LoadState<T>>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0) // 다시 시도할 때마다 1씩 증가 → 아래 useEffect 재실행

  useEffect(() => {
    let ignore = false // 응답 전에 화면을 떠나거나 다시 요청하면, 늦게 온 결과는 버린다
    load().then(
      (data) => {
        if (!ignore) setState({ status: 'success', data })
      },
      (error: unknown) => {
        if (ignore) return
        // 개발 중에만 콘솔에 자세한 원인을 남긴다 (화면에는 사용자용 문장만)
        if (import.meta.env.DEV) console.error('[API 요청 실패]', error)
        setState({ status: 'error', error })
      },
    )
    return () => {
      ignore = true
    }
  }, [load, attempt])

  function retry() {
    setState({ status: 'loading' })
    setAttempt((n) => n + 1)
  }

  return { state, retry }
}
