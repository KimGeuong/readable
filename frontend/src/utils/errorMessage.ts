// 에러 → 사용자용 안내 문장
// ⚠️ 서버가 보낸 자세한 오류 내용(에러 메시지, 코드 위치 등)은 절대 화면에 보여주지 않는다.
//    보안상 서버 내부 정보가 드러날 수 있고, 사용자에게는 도움이 안 되기 때문.
// 에러 종류만 필요하므로 api/index.ts(설정·연결 포함)가 아니라 errors.ts 를 직접 가져온다
import { ApiError, type ApiErrorKind } from '../api/errors.ts'

/** 어떤 요청에서 난 에러인지 (같은 404라도 안내 문장이 다를 수 있음) */
export type ErrorContext = 'recommend' | 'book' | 'bookshelf' // bookshelf: 로그인 L1 (문장은 기존 것을 그대로 씀)

export interface UserMessage {
  title: string
  description: string
  /** "다시 시도" 버튼을 보여줄지 (같은 요청을 다시 보내면 나아질 수 있는 경우만) */
  canRetry: boolean
}

export function toUserMessage(error: unknown, context: ErrorContext): UserMessage {
  // ApiError가 아니면(예: 코드 실수) 서버 오류와 똑같이 안내
  const kind: ApiErrorKind = error instanceof ApiError ? error.kind : 'server'

  // L3: 시간 초과는 "책을 찾는" 화면(추천·상세)에서만 새 문장. 내 책장은 지금처럼 연결 실패 문장
  if (kind === 'timeout' && context !== 'bookshelf') {
    return {
      title: '시간이 너무 오래 걸렸어요',
      description: '책을 찾는 데 시간이 너무 오래 걸렸어요. 다시 시도해 주세요.',
      canRetry: true,
    }
  }

  switch (kind) {
    case 'network':
    case 'timeout': // 내 책장 (위에서 걸러지지 않은 경우) — L2까지와 같은 문장
      return {
        title: '서버에 연결할 수 없어요',
        description: '인터넷 연결을 확인하거나, 잠시 후 다시 시도해 주세요.',
        canRetry: true,
      }
    case 'validation':
      return {
        title: '입력한 내용을 확인해 주세요',
        description: '읽고 싶은 책을 문장으로 다시 입력한 뒤 검색해 주세요.',
        canRetry: false, // 같은 입력을 다시 보내도 똑같이 실패하므로
      }
    case 'not_found':
      return context === 'book'
        ? {
            title: '책 정보를 찾을 수 없어요',
            description: '책 정보가 바뀌었거나 삭제되었을 수 있어요. 결과 목록에서 다른 책을 골라 주세요.',
            canRetry: false,
          }
        : {
            title: '요청한 정보를 찾을 수 없어요',
            description: '처음 화면에서 다시 검색해 주세요.',
            canRetry: false,
          }
    case 'server':
    default:
      return {
        title: '일시적인 오류가 생겼어요',
        description: '잠시 후 다시 시도해 주세요. 계속되면 나중에 다시 방문해 주세요.',
        canRetry: true,
      }
  }
}
