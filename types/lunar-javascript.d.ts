// `lunar-javascript`는 타입 선언을 제공하지 않는 순수 JS(CommonJS) 패키지다.
// 사주 계산 엔진(lib/saju)이 실제로 사용하는 표면만 최소한으로 선언한다.
declare module "lunar-javascript" {
  export class EightChar {
    setSect(sect: 1 | 2): void;
    getSect(): 1 | 2;

    getYear(): string;
    getYearGan(): string;
    getYearZhi(): string;
    getYearHideGan(): string[];
    getYearShiShenGan(): string;
    getYearShiShenZhi(): string[];

    getMonth(): string;
    getMonthGan(): string;
    getMonthZhi(): string;
    getMonthHideGan(): string[];
    getMonthShiShenGan(): string;
    getMonthShiShenZhi(): string[];

    getDay(): string;
    getDayGan(): string;
    getDayZhi(): string;
    getDayHideGan(): string[];
    getDayShiShenZhi(): string[];

    getTime(): string;
    getTimeGan(): string;
    getTimeZhi(): string;
    getTimeHideGan(): string[];
    getTimeShiShenGan(): string;
    getTimeShiShenZhi(): string[];
  }

  export class Lunar {
    static fromYmdHms(
      lunarYear: number,
      lunarMonth: number, // 음수면 해당 월의 윤달
      lunarDay: number,
      hour: number,
      minute: number,
      second: number,
    ): Lunar;
    getYear(): number;
    getMonth(): number; // 음수면 윤달
    getDay(): number;
    getHour(): number;
    getMinute(): number;
    isLeap(): boolean;
    getSolar(): Solar;
    getEightChar(): EightChar;
    toString(): string;
  }

  export class Solar {
    static fromYmdHms(
      year: number,
      month: number,
      day: number,
      hour: number,
      minute: number,
      second: number,
    ): Solar;
    getYear(): number;
    getMonth(): number;
    getDay(): number;
    getHour(): number;
    getMinute(): number;
    getLunar(): Lunar;
    toYmd(): string;
    toString(): string;
  }
}
