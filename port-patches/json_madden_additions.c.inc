/* ---- Madden NFL 17: Parser and read access (the game parses JSON and reads values back) ----
 * sce::Json::ValueType numbering matches JT_*: 0 null, 1 bool, 2 int, 3 uint, 4 real, 5 string,
 * 6 array, 7 object. Missing keys/indices yield a shared null Value, as the library's default
 * null-access behaviour; setNullAccessCallBack is recorded but not invoked. */
static JValue json_null_value;
static ABI int32_t value_set_null_access_cb(JValue *self, void *callback, void *user) {
    (void)self; (void)callback; (void)user; ONCE("Value::setNullAccessCallBack (recorded, not used)"); return 0;
}
static ABI uint32_t value_get_type(const JValue *self) { return self->type; }
static ABI int64_t value_get_integer(const JValue *self) {
    switch (self->type) {
    case JT_INT: return self->v.i;
    case JT_UINT: return (int64_t)self->v.u;
    case JT_REAL: return (int64_t)self->v.r;
    case JT_BOOL: return (int64_t)self->v.b;
    default: return 0;
    }
}
static ABI int32_t value_get_boolean(const JValue *self) {
    switch (self->type) {
    case JT_BOOL: return self->v.b?1:0;
    case JT_INT: return self->v.i!=0;
    case JT_UINT: return self->v.u!=0;
    case JT_REAL: return self->v.r!=0;
    default: return 0;
    }
}
/* getString returns a String&; the handle lives in the Value's reserved words (layout is ours). */
static ABI const JString *value_get_string(const JValue *self) {
    static const JString empty={NULL};
    if (self->type!=JT_STRING) return &empty;
    JString *handle=(JString *)&((JValue *)self)->reserved[0];
    handle->text=self->v.s;
    return handle;
}
static ABI uint64_t value_count(const JValue *self) {
    return (self->type==JT_ARRAY || self->type==JT_OBJECT) && self->v.list ? self->v.list->count : 0;
}
static ABI const JValue *value_at_index(const JValue *self, uint64_t index) {
    if ((self->type!=JT_ARRAY && self->type!=JT_OBJECT) || !self->v.list) return &json_null_value;
    for (const JNode *n=self->v.list->head;n;n=n->next,--index) if (!index) return &n->value;
    return &json_null_value;
}
static ABI const JValue *value_at_key(const JValue *self, const char *key) {
    if (self->type!=JT_OBJECT || !self->v.list || !key) return &json_null_value;
    for (const JNode *n=self->v.list->head;n;n=n->next) if (n->key && !strcmp(n->key,key)) return &n->value;
    return &json_null_value;
}
static ABI int32_t value_set_array(JValue *self, const JArray *array) {
    JList *copy=list_copy(array->list);
    value_free(self);
    self->type=JT_ARRAY; self->v.list=copy;
    return 0;
}
static ABI uint64_t string_size(const JString *self) { return self->text?strlen(self->text):0; }

/* Parser: recursive descent over [text, text+size). */
typedef struct { const char *p, *end; int depth; } JParser;
#define JSON_PARSE_ERROR ((int32_t)0x80BF0002)
static void skip_ws(JParser *ps) { while (ps->p<ps->end && (*ps->p==' '||*ps->p=='\t'||*ps->p=='\n'||*ps->p=='\r')) ps->p++; }
static int parse_value(JParser *ps, JValue *out);
static void put_utf8(Buffer *b, uint32_t cp) {
    char u[4]; int n=0;
    if (cp<0x80) { u[n++]=(char)cp; }
    else if (cp<0x800) { u[n++]=(char)(0xC0|(cp>>6)); u[n++]=(char)(0x80|(cp&0x3F)); }
    else if (cp<0x10000) { u[n++]=(char)(0xE0|(cp>>12)); u[n++]=(char)(0x80|((cp>>6)&0x3F)); u[n++]=(char)(0x80|(cp&0x3F)); }
    else { u[n++]=(char)(0xF0|(cp>>18)); u[n++]=(char)(0x80|((cp>>12)&0x3F)); u[n++]=(char)(0x80|((cp>>6)&0x3F)); u[n++]=(char)(0x80|(cp&0x3F)); }
    put(b,u,(size_t)n);
}
static int parse_hex4(JParser *ps, uint32_t *out) {
    if (ps->end-ps->p<4) return 0;
    uint32_t v=0;
    for (int i=0;i<4;++i) {
        char c=ps->p[i]; v<<=4;
        if (c>='0'&&c<='9') v|=(uint32_t)(c-'0'); else if (c>='a'&&c<='f') v|=(uint32_t)(c-'a'+10);
        else if (c>='A'&&c<='F') v|=(uint32_t)(c-'A'+10); else return 0;
    }
    ps->p+=4; *out=v; return 1;
}
static int parse_string(JParser *ps, char **out) { /* ps->p at the opening quote */
    Buffer b={0};
    ps->p++;
    while (ps->p<ps->end && *ps->p!='"') {
        unsigned char c=(unsigned char)*ps->p++;
        if (c=='\\') {
            if (ps->p>=ps->end) { free(b.data); return 0; }
            char e=*ps->p++;
            switch (e) {
            case '"': put(&b,"\"",1); break; case '\\': put(&b,"\\",1); break; case '/': put(&b,"/",1); break;
            case 'b': put(&b,"\b",1); break; case 'f': put(&b,"\f",1); break; case 'n': put(&b,"\n",1); break;
            case 'r': put(&b,"\r",1); break; case 't': put(&b,"\t",1); break;
            case 'u': {
                uint32_t cp;
                if (!parse_hex4(ps,&cp)) { free(b.data); return 0; }
                if (cp>=0xD800 && cp<=0xDBFF && ps->end-ps->p>=6 && ps->p[0]=='\\' && ps->p[1]=='u') {
                    uint32_t lo; const char *save=ps->p; ps->p+=2;
                    if (parse_hex4(ps,&lo) && lo>=0xDC00 && lo<=0xDFFF) cp=0x10000+((cp-0xD800)<<10)+(lo-0xDC00);
                    else ps->p=save;
                }
                put_utf8(&b,cp); break;
            }
            default: free(b.data); return 0;
            }
        } else if (c<0x20) { free(b.data); return 0; }
        else put(&b,(const char *)&c,1);
    }
    if (ps->p>=ps->end) { free(b.data); return 0; }
    ps->p++; /* closing quote */
    *out=b.data?b.data:xstrdup("");
    return 1;
}
static int parse_number(JParser *ps, JValue *out) {
    const char *start=ps->p; int real=0;
    if (ps->p<ps->end && *ps->p=='-') ps->p++;
    while (ps->p<ps->end && ((*ps->p>='0'&&*ps->p<='9')||*ps->p=='.'||*ps->p=='e'||*ps->p=='E'||*ps->p=='+'||*ps->p=='-')) {
        if (*ps->p=='.'||*ps->p=='e'||*ps->p=='E') real=1;
        ps->p++;
    }
    char text[64]; size_t n=(size_t)(ps->p-start);
    if (n==0 || n>=sizeof text) return 0;
    memcpy(text,start,n); text[n]=0;
    char *endp=NULL;
    if (real) { out->type=JT_REAL; out->v.r=strtod(text,&endp); }
    else if (text[0]=='-') { out->type=JT_INT; out->v.i=strtoll(text,&endp,10); }
    else { unsigned long long u=strtoull(text,&endp,10); if (u<=(unsigned long long)INT64_MAX) { out->type=JT_INT; out->v.i=(int64_t)u; } else { out->type=JT_UINT; out->v.u=u; } }
    return endp && *endp==0;
}
static int parse_value(JParser *ps, JValue *out) {
    skip_ws(ps);
    if (ps->p>=ps->end || ps->depth>512) return 0;
    char c=*ps->p;
    memset(out,0,sizeof *out);
    if (c=='{' || c=='[') {
        int object=c=='{';
        ps->p++; ps->depth++;
        out->type=object?JT_OBJECT:JT_ARRAY;
        out->v.list=xcalloc(1,sizeof *out->v.list);
        skip_ws(ps);
        if (ps->p<ps->end && *ps->p==(object?'}':']')) { ps->p++; ps->depth--; return 1; }
        for (;;) {
            char *key=NULL;
            skip_ws(ps);
            if (object) {
                if (ps->p>=ps->end || *ps->p!='"' || !parse_string(ps,&key)) return 0;
                skip_ws(ps);
                if (ps->p>=ps->end || *ps->p!=':') { free(key); return 0; }
                ps->p++;
            }
            JNode *node=list_append(out->v.list,NULL);
            node->key=key;
            if (!parse_value(ps,&node->value)) return 0;
            skip_ws(ps);
            if (ps->p>=ps->end) return 0;
            if (*ps->p==',') { ps->p++; continue; }
            if (*ps->p==(object?'}':']')) { ps->p++; ps->depth--; return 1; }
            return 0;
        }
    }
    if (c=='"') { out->type=JT_STRING; return parse_string(ps,&out->v.s); }
    if (c=='t' && ps->end-ps->p>=4 && !memcmp(ps->p,"true",4)) { ps->p+=4; out->type=JT_BOOL; out->v.b=1; return 1; }
    if (c=='f' && ps->end-ps->p>=5 && !memcmp(ps->p,"false",5)) { ps->p+=5; out->type=JT_BOOL; out->v.b=0; return 1; }
    if (c=='n' && ps->end-ps->p>=4 && !memcmp(ps->p,"null",4)) { ps->p+=4; out->type=JT_NULL; return 1; }
    if (c=='-' || (c>='0' && c<='9')) return parse_number(ps,out);
    return 0;
}
/* int Parser::parse(Value &out, const char *text, size_t size) */
static ABI int32_t parser_parse(JValue *out, const char *text, uint64_t size) {
    ONCE("Parser::parse");
    if (!out || !text) return JSON_PARSE_ERROR;
    JParser ps={text,text+size,0};
    JValue parsed;
    if (!parse_value(&ps,&parsed)) { value_free(&parsed); if (getenv("TLG_JSON_LOG")) printf("Runtime: sce::Json parse error at byte %zu\n",(size_t)(ps.p-text)); return JSON_PARSE_ERROR; }
    skip_ws(&ps);
    if (ps.p!=ps.end) { value_free(&parsed); return JSON_PARSE_ERROR; }
    value_free(out);
    *out=parsed;
    if (getenv("TLG_JSON_LOG")) printf("Runtime: sce::Json parsed %llu bytes (type %u)\n",(unsigned long long)size,out->type);
    return 0;
}
